from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from xs_abi.data.config import load_config
from xs_abi.data.rules.temporal import apply_count_multiplier


@pytest.fixture
def cfg():
    return load_config(Path("semantic/config/seed.yml"))


def test_baseline_weekday_returns_one(cfg):
    """非周末 非 Q4 非春节窗口 → 乘数 1.0."""
    # 2025-07-15 周二，7 月非 Q4，远离春节
    assert apply_count_multiplier(date(2025, 7, 15), cfg) == 1.0


def test_weekend_drops(cfg):
    """周末 7 月 → 仅受 weekend 影响."""
    # 2025-07-19 周六
    m = apply_count_multiplier(date(2025, 7, 19), cfg)
    assert m == cfg.temporal_patterns.weekend_apply_drop


def test_q4_boost_on_weekday(cfg):
    """Q4 工作日 → 仅受 Q4 影响."""
    # 2025-11-04 周二
    m = apply_count_multiplier(date(2025, 11, 4), cfg)
    assert m == cfg.temporal_patterns.q4_apply_boost


def test_weekend_in_q4_multiplicative(cfg):
    """Q4 周六 → 两个乘数相乘."""
    # 2025-10-04 周六
    m = apply_count_multiplier(date(2025, 10, 4), cfg)
    tp = cfg.temporal_patterns
    assert abs(m - tp.weekend_apply_drop * tp.q4_apply_boost) < 1e-9


def test_spring_festival_pre_boost_2026(cfg):
    """2026 春节是 2/17，所以 2/3 - 2/16 是 pre 窗口."""
    # 2026-02-10 周二，是 CNY(2/17) 前 7 天
    m = apply_count_multiplier(date(2026, 2, 10), cfg)
    # 不是周末，不在 Q4，只受 pre_boost
    assert m == cfg.temporal_patterns.spring_festival_pre_boost


def test_spring_festival_post_drop_2025(cfg):
    """2025 春节是 1/29，所以 1/30 - 2/12 是 post 窗口."""
    # 2025-02-04 周二，是 CNY(1/29) 后 6 天
    m = apply_count_multiplier(date(2025, 2, 4), cfg)
    assert m == cfg.temporal_patterns.spring_festival_post_drop
