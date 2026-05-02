"""模型打分生成器（Phase 4g 多模型版本支持）.

从 dim_model.WHERE status='ACTIVE' AND model_type='credit_score' 抽：
- model_v2 (主力，90% 流量)
- model_v3 (灰度，10% 流量)

score_bin 近似均匀分布 0-4（bin 4 略高 ~27%，bin 0-3 各 ~18%），
模拟真实评分头部相对稀疏. Phase 1 保留固定阈值便于 hazard 验收.

RNG 消费顺序：score uniform → choice(model_name)。
Do NOT reorder.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


# 多模型流量分配 — 与 dim_model 中 status='ACTIVE' AND model_type='credit_score' 对齐
# 不直接读 dim_model 是因为 scores 在 dim_model 入库前就跑了。两边在 static_dictionaries 维护。
_ACTIVE_CREDIT_MODELS = [
    ("model_v2", "2.0", 0.9),
    ("model_v3", "3.0", 0.1),
]


def gen_scores(
    applies: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    n = len(applies)
    scores = rng.uniform(300, 850, n).round(0)
    bins = np.digitize(scores, [400, 500, 600, 700])

    # 多模型流量分配
    model_names = [m[0] for m in _ACTIVE_CREDIT_MODELS]
    probs = [m[2] for m in _ACTIVE_CREDIT_MODELS]
    chosen = rng.choice(model_names, size=n, p=probs)
    version_map = {m[0]: m[1] for m in _ACTIVE_CREDIT_MODELS}
    versions = np.array([version_map[c] for c in chosen])

    return pd.DataFrame({
        "apply_id": applies["apply_id"].values,
        "cust_id": applies["cust_id"].values,
        "model_name": chosen,
        "model_version": versions,
        "score": scores,
        "score_bin": bins,
        "score_date": applies["apply_date"].values,
    })
