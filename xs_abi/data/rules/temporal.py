"""时间季节性 + 周规律 + 春节效应.

乘性叠加：周末抑制同时作用于 Q4/春节加成，模拟"周末整体压制消费行为"的场景.
春节窗口从 config 的实际 CNY 日期算 ±14 天，避免硬编码月份日期错位.
"""
from __future__ import annotations

from datetime import date, timedelta

from xs_abi.data.config import SeedConfig


_WINDOW_DAYS = 14


def apply_count_multiplier(d: date, cfg: SeedConfig) -> float:
    """返回某一天申请量的乘数（相对基线）."""
    m = 1.0
    tp = cfg.temporal_patterns
    # 周末
    if d.weekday() >= 5:
        m *= tp.weekend_apply_drop
    # Q4 加成
    if d.month in (10, 11, 12):
        m *= tp.q4_apply_boost
    # 春节前 14 天 → 升，春节后 14 天 → 降（按实际 CNY 日期）
    for cny in tp.spring_festival_dates:
        pre_start = cny - timedelta(days=_WINDOW_DAYS)
        pre_end = cny - timedelta(days=1)
        post_start = cny + timedelta(days=1)
        post_end = cny + timedelta(days=_WINDOW_DAYS)
        if pre_start <= d <= pre_end:
            m *= tp.spring_festival_pre_boost
        elif post_start <= d <= post_end:
            m *= tp.spring_festival_post_drop
    return m
