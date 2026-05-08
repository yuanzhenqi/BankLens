"""策略决策生成器.

rule_pool 从 dim_credit_rule 字典加载（Phase 4g 重构 — 单一来源）。
RNG 消费顺序：per-row: integers(1, max_hits+1) 决定命中规则数 → choice(pool, size) 抽规则.
Do NOT reorder.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.generators.static_dictionaries import get_credit_rules


def gen_decisions(applies: pd.DataFrame, scores: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    # 从 dim_credit_rule 加载规则池（单一来源）
    rule_pool = get_credit_rules()["rule_id"].tolist()

    merged = applies.merge(scores[["apply_id", "score_bin"]], on="apply_id")
    max_hits = min(4, len(rule_pool))  # 每笔至多命中 3 条
    hits = [
        ",".join(rng.choice(rule_pool, size=rng.integers(1, max_hits), replace=False))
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
