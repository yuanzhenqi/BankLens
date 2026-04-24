"""基础变量取值生成器, 含 PSI 漂移注入.

每个 apply 产出 3 条 feature 记录: age / credit_score_bin / income_level_num.
age 会根据 drift.age_shift_for_date 按时间漂移（模拟 2025-09 新渠道上线）.

注意：seed.yml 的 income_level 漂移事件目前未在生成器中消费——drift.py
已有 income_shift_for_date 可用，留给 Phase 2 或需要时接入（categorical
变量需要额外的概率翻转逻辑，非本任务范围）.

RNG 消费顺序：本函数不消费 RNG（纯查表 + 映射）. 确定性由上游保证.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.drift import age_shift_for_date


_INCOME_MAP = {"low": 1.0, "mid": 2.0, "high": 3.0}


def gen_features(
    applies: pd.DataFrame, customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    assert customers["cust_id"].is_unique, "customers.cust_id must be unique"
    base = applies.merge(
        customers[["cust_id", "age", "income_level", "credit_score_bin"]], on="cust_id"
    )
    n = len(base)

    # 按 apply_date 建立 shift 查找表（仅有 ~350 个唯一日期，而非 50k）
    unique_dates = pd.Series(base["apply_date"]).unique()
    shift_map = {d: age_shift_for_date(d, cfg) for d in unique_dates}
    shifts = base["apply_date"].map(shift_map).to_numpy(dtype=float)
    ages = base["age"].to_numpy() + shifts

    age_df = pd.DataFrame({
        "cust_id": base["cust_id"].values,
        "apply_date": base["apply_date"].values,
        "feature_name": "age",
        "feature_value": ages,
        "feature_value_str": ages.astype(int).astype(str),
        "feature_bin": np.minimum((ages // 10).astype(int), 7),
        "feature_version": "1.0",
    })

    credit_df = pd.DataFrame({
        "cust_id": base["cust_id"].values,
        "apply_date": base["apply_date"].values,
        "feature_name": "credit_score_bin",
        "feature_value": base["credit_score_bin"].astype(float).values,
        "feature_value_str": base["credit_score_bin"].astype(str).values,
        "feature_bin": base["credit_score_bin"].astype(int).values,
        "feature_version": "1.0",
    })

    inc_values = base["income_level"].map(_INCOME_MAP).to_numpy()
    income_df = pd.DataFrame({
        "cust_id": base["cust_id"].values,
        "apply_date": base["apply_date"].values,
        "feature_name": "income_level_num",
        "feature_value": inc_values,
        "feature_value_str": base["income_level"].values,
        "feature_bin": inc_values.astype(int),
        "feature_version": "1.0",
    })

    return pd.concat([age_df, credit_df, income_df], ignore_index=True)
