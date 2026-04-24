"""申请流水生成器（含时间季节性）.

RNG 消费顺序：日期抽样 → 客户抽样 → 产品抽样 → 渠道抽样 → 金额抽样(per-product) → 审批状态抽样.
Do NOT reorder.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.temporal import apply_count_multiplier


def gen_applies(
    customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    # 1. 用 temporal multiplier 加权日期分布
    days = pd.date_range(cfg.date_start, cfg.date_end, freq="D").date
    weights = np.array([apply_count_multiplier(d, cfg) for d in days])
    weights = weights / weights.sum()
    # 2. 从中采样 apply_count 个日期
    # Sample indices then look up dates — more robust than rng.choice
    # on an object-dtype ndarray of date, which has been numpy-version fragile.
    date_idx = rng.choice(len(days), size=cfg.apply_count, p=weights)
    apply_dates = days[date_idx]
    # 3. 随机分配客户
    cust_ids = rng.choice(customers["cust_id"].values, size=cfg.apply_count)
    # 4. 产品 / 渠道分布
    products = rng.choice(["CC", "CL", "AUTO"], size=cfg.apply_count, p=[0.4, 0.5, 0.1])
    channels = rng.choice(["branch", "app", "third_party"], size=cfg.apply_count, p=[0.2, 0.6, 0.2])
    # 5. 申请金额（product-conditional lognormal，近似业务水平）
    # Product-conditional amount distributions:
    #   CC: median ~10k (mean 9.2, sigma 0.5) — 信用卡分期
    #   CL: median ~22k (mean 10.0, sigma 0.6) — 消费贷
    #   AUTO: median ~150k (mean 11.9, sigma 0.5) — 车贷
    amounts = np.empty(cfg.apply_count)
    for p_code, mean_ln, sigma_ln in [("CC", 9.2, 0.5), ("CL", 10.0, 0.6), ("AUTO", 11.9, 0.5)]:
        mask = products == p_code
        n_p = int(mask.sum())
        if n_p:
            amounts[mask] = rng.lognormal(mean=mean_ln, sigma=sigma_ln, size=n_p)
    amounts = amounts.round(2)
    # 6. 审批状态：APPROVED / PENDING / REJECTED
    rand = rng.random(cfg.apply_count)
    statuses = np.where(
        rand < cfg.approval_rate,
        "APPROVED",
        np.where(rand < cfg.approval_rate + 0.03, "PENDING", "REJECTED"),
    )
    apply_ids = [f"A{i:08d}" for i in range(cfg.apply_count)]
    return pd.DataFrame({
        "apply_id": apply_ids,
        "cust_id": cust_ids,
        "apply_date": apply_dates,
        "apply_amount": amounts,
        "product_type": products,
        "channel": channels,
        "apply_status": statuses,
    })
