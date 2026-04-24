"""时间季节性 + 周规律 + 春节效应."""
from __future__ import annotations

from datetime import date

from xs_abi.data.config import SeedConfig


def apply_count_multiplier(d: date, cfg: SeedConfig) -> float:
    """返回某一天申请量的乘数（相对基线）."""
    m = 1.0
    tp = cfg.temporal_patterns
    # 周末（Mon=0, Sat=5, Sun=6）
    if d.weekday() >= 5:
        m *= tp.weekend_apply_drop
    # Q4 加成
    if d.month in (10, 11, 12):
        m *= tp.q4_apply_boost
    # 春节前 2 周（简化：1 月下旬 + 2 月上旬）
    if (d.month == 1 and d.day >= 15) or (d.month == 2 and d.day <= 10):
        m *= tp.spring_festival_pre_boost
    # 春节后骤降（2 月中下旬）
    if d.month == 2 and 11 <= d.day <= 25:
        m *= 0.7
    return m
