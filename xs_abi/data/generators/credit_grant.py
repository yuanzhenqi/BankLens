"""授信表造数：每个 (cust_id, product_type) 按概率发一笔，used_amount 派生自 loans."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import CreditGrantConfig


_PRODUCTS = ("CC", "CL", "AUTO")
_STATUSES = ("ACTIVE", "EXPIRED", "FROZEN")


def gen_credit_grant(
    customers: pd.DataFrame,
    loans: pd.DataFrame,
    cfg: CreditGrantConfig,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """返回 dwd_credit_grant DataFrame.

    used_amount = SUM(principal_balance) over loans
                  WHERE loan_status IN ('NORMAL','OVERDUE')
                  GROUP BY (cust_id, product_type),
    上限不超过 credit_limit.
    """
    used_idx: dict[tuple[str, str], float] = (
        loans[loans["loan_status"].isin(["NORMAL", "OVERDUE"])]
        .groupby(["cust_id", "product_type"])["principal_balance"]
        .sum().to_dict()
    )

    status_probs = [cfg.status_distribution.get(s, 0.0) for s in _STATUSES]

    rows: list[dict] = []
    for cust in customers.itertuples(index=False):
        for product in _PRODUCTS:
            if rng.random() > cfg.grant_probabilities.get(product, 0.0):
                continue
            level_map = cfg.base_limits.get(cust.income_level, {})
            base = level_map.get(product)
            if base is None:
                continue
            score_bin = int(getattr(cust, "credit_score_bin", 3))
            mult_idx = max(0, min(4, score_bin - 1))
            credit_limit = round(base * cfg.score_multiplier[mult_idx], 2)
            used = float(used_idx.get((cust.cust_id, product), 0.0))
            status = str(rng.choice(_STATUSES, p=status_probs))
            grant_date = pd.Timestamp(cust.register_date).date()
            expire_date = grant_date + timedelta(days=cfg.expire_days)
            rows.append({
                "grant_id": f"GRT_{cust.cust_id}_{product}",
                "cust_id": cust.cust_id,
                "product_type": product,
                "credit_limit": credit_limit,
                "used_amount": min(used, credit_limit),
                "grant_date": grant_date,
                "expire_date": expire_date,
                "status": status,
            })
    return pd.DataFrame(rows)
