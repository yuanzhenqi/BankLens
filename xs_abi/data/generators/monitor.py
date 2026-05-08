"""模型监控日报生成器.

Phase 1: psi/ks/auc 用 rng.normal 合成，不消费 scores 参数.
Phase 2 会从真实 scores 分布对比基期计算 PSI/KS，`scores` 参数为此预留接口.

model_v1: 稳定 KS ≈ 0.32, PSI ≈ 0.05, AUC ≈ 0.72
model_v2: 从 cfg.model_decay[0].start_date 起, KS 从 ks_start 线性下滑到 ks_end
          (跨越 duration_days), 之后维持 ks_end.
model_v3: 灰度阶段，KS ≈ 0.45（不衰减），按月汇总（每月末一行）。

RNG 消费顺序（per day）：model_v1 的 psi/ks/auc/sample_cnt/reject_rate → model_v2 同样 5 个.
model_v3 per-month RNG 在日循环完成后追加（不改变已有 RNG 消费顺序）.
Do NOT reorder.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def _gen_model_v3_rows(scores_v3: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """model_v3 灰度阶段的 monitor — 不衰减，KS 高于 v2."""
    if scores_v3.empty:
        return pd.DataFrame()
    # 取 model_v3 数据的月份范围
    scores_v3 = scores_v3.assign(
        stat_month=pd.to_datetime(scores_v3["score_date"]).dt.to_period("M"),
    )
    months = sorted(scores_v3["stat_month"].unique())
    rows = []
    for m in months:
        stat_date = m.to_timestamp(how="end").date()
        ks = 0.45 + float(rng.normal(0, 0.02))
        ks = max(0.30, min(0.55, ks))
        sample_cnt = int(scores_v3[scores_v3["stat_month"] == m].shape[0])
        rows.append({
            "model_name": "model_v3",
            "model_version": "3.0",
            "stat_date": stat_date,
            "psi": round(0.05 + float(rng.uniform(0, 0.05)), 4),
            "ks": round(ks, 4),
            "auc": round(0.5 + ks / 2, 4),  # AUC ≈ 0.5 + KS/2 估算
            "sample_cnt": sample_cnt,
            "reject_rate": round(float(rng.uniform(0.20, 0.35)), 4),
        })
    return pd.DataFrame(rows)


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

    monitor = pd.DataFrame(rows)

    # Phase 4g: model_v3 灰度阶段 monitor（不衰减）
    if not scores.empty and "model_name" in scores.columns:
        scores_v3 = scores[scores["model_name"] == "model_v3"]
    else:
        scores_v3 = pd.DataFrame()
    v3_rows = _gen_model_v3_rows(scores_v3, rng)
    if not v3_rows.empty:
        monitor = pd.concat([monitor, v3_rows], ignore_index=True)

    return monitor
