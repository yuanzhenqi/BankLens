"""模型监控日报生成器.

Phase 1: psi/ks/auc 用 rng.normal 合成，不消费 scores 参数.
Phase 2 会从真实 scores 分布对比基期计算 PSI/KS，`scores` 参数为此预留接口.

model_v1: 稳定 KS ≈ 0.32, PSI ≈ 0.05, AUC ≈ 0.72
model_v2: 从 cfg.model_decay[0].start_date 起, KS 从 ks_start 线性下滑到 ks_end
          (跨越 duration_days), 之后维持 ks_end.

RNG 消费顺序（per day）：model_v1 的 psi/ks/auc/sample_cnt/reject_rate → model_v2 同样 5 个.
Do NOT reorder.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_monitor(scores: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator) -> pd.DataFrame:
    """生成每日模型监控指标。`scores` 参数 Phase 1 未使用，Phase 2 预留。"""
    rows: list[dict] = []
    decay = next((e for e in cfg.model_decay if e.model == "model_v2"), None)
    for d in pd.date_range(cfg.date_start, cfg.date_end, freq="D").date:
        # model_v1 稳定
        rows.append({
            "model_name": "model_v1",
            "model_version": "1.0",
            "stat_date": d,
            "psi": float(rng.normal(0.05, 0.01)),
            "ks": float(rng.normal(0.32, 0.02)),
            "auc": float(rng.normal(0.72, 0.01)),
            "sample_cnt": int(rng.integers(100, 500)),
            "reject_rate": float(rng.normal(0.75, 0.03)),
        })
        # model_v2 从配置的起点开始 KS 衰减
        if decay:
            if d < decay.start_date:
                ks = decay.ks_start + float(rng.normal(0, 0.01))
            elif d >= decay.start_date + timedelta(days=decay.duration_days):
                ks = decay.ks_end + float(rng.normal(0, 0.01))
            else:
                progress = (d - decay.start_date).days / decay.duration_days
                ks = (
                    decay.ks_start
                    + (decay.ks_end - decay.ks_start) * progress
                    + float(rng.normal(0, 0.005))
                )
        else:
            ks = float(rng.normal(0.35, 0.02))
        rows.append({
            "model_name": "model_v2",
            "model_version": "2.0",
            "stat_date": d,
            "psi": float(rng.normal(0.06, 0.01)),
            "ks": ks,
            "auc": float(rng.normal(0.75, 0.01)),
            "sample_cnt": int(rng.integers(100, 500)),
            "reject_rate": float(rng.normal(0.78, 0.03)),
        })
    return pd.DataFrame(rows)
