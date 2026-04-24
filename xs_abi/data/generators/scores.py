"""模型打分生成器.

score_bin 均匀分布 0-4（Phase 1 设计简化，方便 hazard 验收）.
RNG 消费顺序：score uniform → 无其他.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def gen_scores(applies: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n = len(applies)
    scores = rng.uniform(300, 850, n).round(0)
    # 5 档：<400 / 400-500 / 500-600 / 600-700 / ≥700
    bins = np.digitize(scores, [400, 500, 600, 700])
    return pd.DataFrame({
        "apply_id": applies["apply_id"].values,
        "cust_id": applies["cust_id"].values,
        "model_name": "model_v2",
        "model_version": "2.0",
        "score": scores,
        "score_bin": bins,
        "score_date": applies["apply_date"].values,
    })
