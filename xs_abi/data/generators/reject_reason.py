"""拒绝原因造数：仅 REJECTED apply 有记录，按 fraud + score 决定主因.

RNG 消费顺序：per row 1 次 random。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


_BASE_REASONS = ["RR_INCOME_LOW", "RR_DTI_HIGH", "RR_AGE_OUT", "RR_SCORE_LOW",
                 "RR_OVERDUE_HIST", "RR_BLACKLIST", "RR_DUPLICATE", "RR_DOC_FAIL",
                 "RR_TIMEOUT", "RR_OTHER", "RR_DEVICE_RISK"]
_BASE_PROBS = [0.25, 0.20, 0.05, 0.15, 0.10, 0.05, 0.05, 0.05, 0.03, 0.02, 0.05]


def gen_reject_reason(
    applies: pd.DataFrame,
    fraud: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """返回 dwd_reject_reason DataFrame.

    Rules:
    - 仅 apply_status='REJECTED' 的行有记录。
    - is_flagged=True → reason_code='RR_FRAUD'。
    - 否则按 _BASE_PROBS 抽。
    """
    rejected = applies[applies["apply_status"] == "REJECTED"].copy()
    if rejected.empty:
        return pd.DataFrame(columns=["apply_id", "reason_code", "sub_reason", "reject_date"])

    fraud_idx = fraud.set_index("apply_id")["is_flagged"].to_dict()
    rows = []
    for r in rejected.itertuples(index=False):
        if fraud_idx.get(r.apply_id, False):
            reason = "RR_FRAUD"
        else:
            reason = str(rng.choice(_BASE_REASONS, p=_BASE_PROBS))
        rows.append({
            "apply_id": r.apply_id,
            "reason_code": reason,
            "sub_reason": None,
            "reject_date": r.apply_date,
        })
    return pd.DataFrame(rows)
