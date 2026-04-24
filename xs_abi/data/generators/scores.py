"""模型打分生成器.

score_bin 近似均匀分布 0-4（bin 4 略高 ~27%，bin 0-3 各 ~18%），
模拟真实评分头部相对稀疏. Phase 1 保留固定阈值便于 hazard 验收.

RNG 消费顺序：score uniform → 无其他.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_scores(
    applies: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    n = len(applies)
    scores = rng.uniform(300, 850, n).round(0)
    bins = np.digitize(scores, [400, 500, 600, 700])
    # 从 cfg 读 model_name，避免和 monitor 生成器的 cfg.model_decay[0].model 脱钩
    model_name = cfg.model_decay[0].model if cfg.model_decay else "model_v2"
    return pd.DataFrame({
        "apply_id": applies["apply_id"].values,
        "cust_id": applies["cust_id"].values,
        "model_name": model_name,
        "model_version": "2.0",
        "score": scores,
        "score_bin": bins,
        "score_date": applies["apply_date"].values,
    })
