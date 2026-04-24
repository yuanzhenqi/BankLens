"""客户标签生成."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_customer_tags(
    customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    rows = []
    for _, c in customers.iterrows():
        for group, values in cfg.customer.tags.items():
            rows.append({
                "cust_id": c["cust_id"],
                "tag_group": group,
                "tag_value": rng.choice(values),
                "effective_date": c["register_date"] + timedelta(days=int(rng.integers(0, 30))),
                "expire_date": None,
            })
    return pd.DataFrame(rows)
