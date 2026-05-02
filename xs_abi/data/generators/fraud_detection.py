"""反欺诈识别造数：每笔 apply 都过反欺诈，约 5% flagged."""
from __future__ import annotations

import numpy as np
import pandas as pd


_FRAUD_TYPES = ["DEVICE_REUSE", "IP_MISMATCH", "ID_FAKE",
                "ADDRESS_BLACKLIST", "TRANSACTION_RISK",
                "VELOCITY_ABNORMAL", "OTHER"]
_FRAUD_TYPE_PROBS = [0.30, 0.20, 0.15, 0.10, 0.10, 0.10, 0.05]
_FLAG_THRESHOLD = 0.2  # Beta(0.5,9) 95th pct ≈ 0.197；P(X≥0.2)≈5%


def gen_fraud_detection(applies: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """返回 dwd_fraud_detection DataFrame.

    fraud_score: Beta(0.5, 9) — 右偏，多数低分。
    是否 flagged: score >= 0.7（约 5%）。
    Flagged 才有 fraud_type，按概率分布从 _FRAUD_TYPES 抽。
    """
    n = len(applies)
    scores = rng.beta(0.5, 9.0, n)
    flagged = scores >= _FLAG_THRESHOLD
    types = [
        str(rng.choice(_FRAUD_TYPES, p=_FRAUD_TYPE_PROBS)) if f else None
        for f in flagged
    ]
    return pd.DataFrame({
        "apply_id": applies["apply_id"].values,
        "fraud_score": np.round(scores, 4),
        "fraud_type": types,
        "is_flagged": flagged,
        "detection_date": applies["apply_date"].values,
    })
