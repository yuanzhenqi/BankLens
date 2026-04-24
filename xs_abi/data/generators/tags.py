"""客户标签生成."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_customer_tags(
    customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    """每客户 × 每 tag_group 产出一行 tag. 向量化实现, O(n_tags) iterations over groups.

    RNG 消费顺序按 tag_groups 字典序：对每个 group 先 choice(values, n) 再 integers(0, 30, n).
    """
    assert "register_date" in customers.columns, "customers must contain register_date"
    n = len(customers)
    frames: list[pd.DataFrame] = []
    for group, values in cfg.customer.tags.items():
        tag_values = rng.choice(values, n)
        offsets = rng.integers(0, 30, n)
        effective_dates = [
            d + timedelta(days=int(x))
            for d, x in zip(customers["register_date"].values, offsets)
        ]
        frames.append(pd.DataFrame({
            "cust_id": customers["cust_id"].values,
            "tag_group": group,
            "tag_value": tag_values,
            "effective_date": effective_dates,
            "expire_date": None,
        }))
    return pd.concat(frames, ignore_index=True)
