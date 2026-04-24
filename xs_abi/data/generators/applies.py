"""申请流水生成器（含时间季节性）.

RNG 消费顺序：日期抽样 → 客户抽样 → 产品抽样 → 渠道抽样 → 金额抽样 → 审批状态抽样.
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
    apply_dates = rng.choice(days, size=cfg.apply_count, p=weights)
    # 3. 随机分配客户
    cust_ids = rng.choice(customers["cust_id"].values, size=cfg.apply_count)
    # 4. 产品 / 渠道分布
    products = rng.choice(["CC", "CL", "AUTO"], size=cfg.apply_count, p=[0.4, 0.5, 0.1])
    channels = rng.choice(["branch", "app", "third_party"], size=cfg.apply_count, p=[0.2, 0.6, 0.2])
    # 5. 申请金额（lognormal，近似业务水平）
    amounts = rng.lognormal(mean=10.0, sigma=0.6, size=cfg.apply_count).round(2)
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
