"""策略决策生成器."""
from __future__ import annotations

import numpy as np
import pandas as pd


def gen_decisions(applies: pd.DataFrame, scores: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    merged = applies.merge(scores[["apply_id", "score_bin"]], on="apply_id")
    rule_pool = ["R001_age", "R002_score", "R003_income", "R004_overdue"]
    hits = [
        ",".join(rng.choice(rule_pool, size=rng.integers(0, 3), replace=False))
        for _ in range(len(merged))
    ]
    return pd.DataFrame({
        "apply_id": merged["apply_id"].values,
        "cust_id": merged["cust_id"].values,
        "strategy_name": "main_strategy",
        "strategy_version": "1.0",
        "rule_hit": hits,
        "decision": merged["apply_status"].values,
        "decision_date": merged["apply_date"].values,
    })
