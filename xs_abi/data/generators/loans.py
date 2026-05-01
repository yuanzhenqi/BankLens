"""贷款生命周期 + 月快照生成器.

Phase 1 简化（重要）：
- 月度快照（每月末），不做日级粒度.
- MOB 0 hazard=0 → FPD 不建模（math.exp(0/s)=1 → base=0）. FPD 指标在 Phase 1
  必为 0，需在 manifest / verify 阶段标注此限制.
- OVERDUE 客户按逾期阶段（M1/M2/M3）使用 cfg.collection_transition.recovery_rate
  中的阶段利率决定催回.
- 催回时客户"补还当期本金"并生成一条 repayment_type='catchup' 记录. 本金单调递减.
- 每月 OVERDUE 下的催回概率按当前 overdue_days 分档：M1(od=30)=70%, M2(od=60)=45%,
  M3(od>=90)=18%. 未催回则 overdue_days += 30 推进阶段.
- overdue_days 每月未催回时 +30，>=180 → CHARGED_OFF（principal 置 0）.
- 贷款到期（mob > term_months）强制 CLOSED.
- CLOSED/CHARGED_OFF 状态后继续发快照，principal=0. 查询时按 loan_status 过滤.
- CHARGED_OFF 保留最后的 overdue_days（≥180）不重置. 查询聚合 overdue_days 时
  务必 filter by loan_status IN ('NORMAL', 'OVERDUE')，否则会被已核销的陈旧值污染.

性能：预计算 hazard 查找表（~5×3×3×60 ≈ 2700 条目），避免 ~220k 次 default_hazard 调用.

RNG 消费顺序（per loan, per active month）：
  NORMAL 态：1 次 rng.random() 测是否违约.
  OVERDUE 态：1 次 rng.random() 测是否催回.
Do NOT reorder.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Tuple

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.hazard import default_hazard


def _month_ends(start: date, end: date) -> list[date]:
    """生成 [start, end] 中每月最后一天的日期列表.

    若 end 不是月末，最后追加 end 作为 "部分月快照"，确保 end 前一天放款的贷款
    也至少有一条 snapshot 记录.
    """
    out: list[date] = []
    d = start.replace(day=1)
    while d <= end:
        if d.month == 12:
            next_month = date(d.year + 1, 1, 1)
        else:
            next_month = date(d.year, d.month + 1, 1)
        month_end = next_month - timedelta(days=1)
        if start <= month_end <= end:
            out.append(month_end)
        d = next_month
    # 若最后一个 month_end 没覆盖到 end（end 在月中），追加 end 作为部分月快照
    if not out or out[-1] < end:
        out.append(end)
    return out


def _build_hazard_table(cfg: SeedConfig, max_mob: int) -> dict[Tuple[int, str, str, int], float]:
    """预计算所有 (score_bin, product, channel, mob) 组合的月度 hazard."""
    table: dict[Tuple[int, str, str, int], float] = {}
    for sb in range(5):
        for p in cfg.default_hazard.product_multipliers:
            for c in cfg.default_hazard.channel_multipliers:
                for mob in range(max_mob + 1):
                    table[(sb, p, c, mob)] = default_hazard(
                        mob=mob, score_bin=sb, product=p, channel=c, cfg=cfg,
                    )
    return table


def _parse_rate_midpoint(rate_range: str) -> float:
    """把 '0.10-0.24' 解析成中位数 0.17."""
    lo, hi = (float(x) for x in rate_range.split("-"))
    return (lo + hi) / 2


def _recovery_rate_for_stage(overdue_days: int, recovery_rates: dict[str, float]) -> float:
    """根据逾期天数返回对应阶段的催回率.

    M1: overdue_days == 30 (first missed payment)
    M2: overdue_days == 60
    M3+: overdue_days >= 90 → use M3 rate (hardest to collect)
    """
    if overdue_days <= 30:
        return recovery_rates.get("M1", 0.70)
    elif overdue_days <= 60:
        return recovery_rates.get("M2", 0.45)
    else:
        return recovery_rates.get("M3", 0.18)


def gen_loans(
    applies: pd.DataFrame,
    scores: pd.DataFrame,
    customers: pd.DataFrame,
    cfg: SeedConfig,
    rng: np.random.Generator,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    approved = (
        applies[applies["apply_status"] == "APPROVED"]
        .merge(scores[["apply_id", "score_bin"]], on="apply_id")
        .merge(customers[["cust_id", "province"]], on="cust_id")
        .reset_index(drop=True)
    )
    n = len(approved)

    # 预提取 numpy 数组（避免循环内 iloc 开销）
    loan_ids = [f"L{i:08d}" for i in range(n)]
    disburse_dates = pd.to_datetime(approved["apply_date"]).dt.date.tolist()
    loan_amounts = approved["apply_amount"].to_numpy()
    products = approved["product_type"].to_numpy()
    channels = approved["channel"].to_numpy()
    cust_ids_arr = approved["cust_id"].to_numpy()
    score_bins = approved["score_bin"].astype(int).to_numpy()
    provinces_arr = approved["province"].to_numpy()

    # 配置驱动的 term 和 apr（M1/M2/M3 修正）
    term_map = {p.product_type: p.term_months for p in cfg.products}
    apr_map = {p.product_type: _parse_rate_midpoint(p.rate_range) for p in cfg.products}
    max_term = max(term_map.values())

    # 阶段催回率（从 cfg 读取）
    recovery_rates: dict[str, float] = cfg.collection_transition.recovery_rate

    # province → region 索引
    province_to_region: dict[str, str] = {}
    for region, provs in cfg.regions.items():
        for p in provs:
            province_to_region[p] = region

    # 预计算 hazard 查找表（P1 性能优化）
    hazard_table = _build_hazard_table(cfg, max_mob=max_term + 12)

    month_ends = _month_ends(cfg.date_start, cfg.date_end)
    snapshot_rows: list[dict] = []
    repayment_rows: list[dict] = []

    for i in range(n):
        loan_id = loan_ids[i]
        disburse = disburse_dates[i]
        amount = float(loan_amounts[i])
        product = products[i]
        channel = channels[i]
        cust_id = cust_ids_arr[i]
        region = province_to_region.get(provinces_arr[i], "其他")
        score_bin = int(score_bins[i])
        term_months = term_map[product]
        apr = apr_map[product]
        installment = amount / term_months

        overdue_days = 0
        principal = amount
        status = "NORMAL"

        for me in month_ends:
            if me < disburse:
                continue
            mob = (me.year - disburse.year) * 12 + (me.month - disburse.month)

            # MOB=0 (放款当月): 只发 snapshot，不处理 hazard/payment
            if mob == 0:
                snapshot_rows.append({
                    "loan_id": loan_id,
                    "cust_id": cust_id,
                    "product_type": product,
                    "channel": channel,
                    "region": region,
                    "loan_amount": amount,
                    "principal_balance": round(principal, 2),
                    "overdue_days": 0,
                    "loan_status": "NORMAL",
                    "stat_date": me,
                    "disbursement_date": disburse,
                    "apr": apr,
                    "term_months": term_months,
                })
                continue

            # MOB >= 1: 正常状态机
            # 到期强制 CLOSED（防止 MOB 无限增长）
            if mob > term_months and status not in ("CLOSED", "CHARGED_OFF"):
                status = "CLOSED"
                principal = 0.0

            payment_made = False
            payment_type = None
            actual_payment = 0.0

            if status == "NORMAL":
                h = hazard_table.get((score_bin, product, channel, mob), 0.0)
                if rng.random() < h:
                    # 模拟违约发生在该月某天均匀分布；月底快照时 dpd 在 [1, 30] 区间
                    overdue_days = int(rng.integers(1, 31))
                    status = "OVERDUE"
                else:
                    # C2 fix: cap payment at remaining principal to avoid overpayment
                    actual_payment = min(installment, principal)
                    principal = max(0.0, principal - actual_payment)
                    payment_made = True
                    payment_type = "scheduled"
                    if principal < 1e-6:
                        principal = 0.0
                        status = "CLOSED"
            elif status == "OVERDUE":
                # Stage is based on CURRENT overdue_days (M1: od==30, M2: od==60, M3: od>=90)
                recovery_rate = _recovery_rate_for_stage(overdue_days, recovery_rates)
                if rng.random() < recovery_rate:
                    # 催回：补还当期本金 + 清逾期天数
                    actual_payment = min(installment, principal)
                    principal = max(0.0, principal - actual_payment)
                    overdue_days = 0
                    status = "NORMAL" if principal > 1e-6 else "CLOSED"
                    if principal < 1e-6:
                        principal = 0.0
                    payment_made = True
                    payment_type = "catchup"
                else:
                    # 未催回：推进到下一阶段
                    overdue_days += 30
                    if overdue_days >= 180:
                        status = "CHARGED_OFF"
                        principal = 0.0
            # CLOSED / CHARGED_OFF：什么都不做，但仍发快照

            # C2 fix: repayment 先于 snapshot 落，确保最后一期不漏
            if payment_made:
                repayment_rows.append({
                    "loan_id": loan_id,
                    "repayment_date": me,
                    "amount": round(actual_payment, 2),
                    "principal": round(actual_payment * 0.7, 2),
                    "interest": round(actual_payment * 0.3, 2),
                    "penalty": 0.0,
                    "period_no": mob,
                    "repayment_type": payment_type,
                })

            snapshot_rows.append({
                "loan_id": loan_id,
                "cust_id": cust_id,
                "product_type": product,
                "channel": channel,
                "region": region,
                "loan_amount": amount,
                "principal_balance": round(principal, 2),
                "overdue_days": overdue_days,
                "loan_status": status,
                "stat_date": me,
                "disbursement_date": disburse,
                "apr": apr,
                "term_months": term_months,
            })

    return pd.DataFrame(snapshot_rows), pd.DataFrame(repayment_rows)
