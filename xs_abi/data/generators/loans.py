"""贷款生命周期 + 月快照生成器.

Phase 1 简化（重要）：
- 月度快照（每月末），不做日级粒度.
- MOB 0 hazard=0 → FPD 不建模（math.exp(0/s)=1 → base=0）. FPD 指标在 Phase 1
  必为 0，需在 manifest / verify 阶段标注此限制.
- OVERDUE 客户按逾期阶段（M1/M2/M3）使用 cfg.collection_transition.recovery_rate
  中的阶段利率决定催回. 与 dwd_collection_case 的案件级仿真保持一致.
- 催回时客户"补还当期本金"并生成一条 repayment_type='catchup' 记录. 本金单调递减.
- overdue_days 每月未催回时 +30，>=180 → CHARGED_OFF（principal 置 0）.
- 贷款到期（mob > term_months）强制 CLOSED.
- CLOSED/CHARGED_OFF 状态后继续发快照，principal=0. 查询时按 loan_status 过滤.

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
    disburse_dates = [
        pd.Timestamp(d).date() if not isinstance(d, date) else d
        for d in approved["apply_date"].values
    ]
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
                    overdue_days = 30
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
                # M3 修正：先累积逾期天数，再按新阶段尝试催回.
                # 语义：每月末 overdue_days += 30（一个月过去了），然后 collection 尝试催回.
                # 这使 M1 阶段在首月末直接进入 M2 阶段的催回尝试（跳过 M1 rate），
                # 从而更真实地反映分期征收效率（与 collection_transition.m2_to_m3=0.40 一致）.
                overdue_days += 30
                # 消费 RNG（保持 per-active-month 一次的消费顺序，与 NORMAL 态对称）
                rec_roll = rng.random()
                if overdue_days >= 180:
                    # 超过 180 天强制核销，rng 已消费（保持 RNG 顺序一致性）
                    status = "CHARGED_OFF"
                    principal = 0.0
                else:
                    rec_rate = _recovery_rate_for_stage(overdue_days, recovery_rates)
                    if rec_roll < rec_rate:
                        # 催回：补还当期本金 + 清逾期天数（C3 fix: decrement principal）
                        actual_payment = min(installment, principal)
                        principal = max(0.0, principal - actual_payment)
                        overdue_days = 0
                        status = "NORMAL" if principal > 1e-6 else "CLOSED"
                        if principal < 1e-6:
                            principal = 0.0
                        payment_made = True
                        payment_type = "catchup"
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
