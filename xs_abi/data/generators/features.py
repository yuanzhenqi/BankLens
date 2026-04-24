"""基础变量取值生成器, 含 PSI 漂移注入.

每个 apply 产出 3 条 feature 记录: age / credit_score_bin / income_level_num.
age 会根据 drift.age_shift_for_date 按时间漂移（模拟 2025-09 新渠道上线）.
"""
from __future__ import annotations

import pandas as pd
import numpy as np

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.drift import age_shift_for_date


def gen_features(
    applies: pd.DataFrame, customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    base = applies.merge(customers[["cust_id", "age", "income_level", "credit_score_bin"]], on="cust_id")
    rows = []
    for _, row in base.iterrows():
        age = row["age"] + age_shift_for_date(row["apply_date"], cfg)
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "age",
            "feature_value": float(age),
            "feature_value_str": str(int(age)),
            "feature_bin": min(int(age // 10), 7),
            "feature_version": "1.0",
        })
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "credit_score_bin",
            "feature_value": float(row["credit_score_bin"]),
            "feature_value_str": str(row["credit_score_bin"]),
            "feature_bin": int(row["credit_score_bin"]),
            "feature_version": "1.0",
        })
        inc_num = {"low": 1.0, "mid": 2.0, "high": 3.0}[row["income_level"]]
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "income_level_num",
            "feature_value": inc_num,
            "feature_value_str": row["income_level"],
            "feature_bin": int(inc_num),
            "feature_version": "1.0",
        })
    return pd.DataFrame(rows)
