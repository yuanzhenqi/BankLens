from __future__ import annotations

from datetime import date
from pathlib import Path

from xs_abi.data.config import load_config
from xs_abi.data.rules.drift import age_shift_for_date


def test_no_shift_before_event():
    cfg = load_config(Path("semantic/config/seed.yml"))
    shift = age_shift_for_date(date(2025, 7, 1), cfg)
    assert shift == 0.0


def test_shift_applied_after_event():
    cfg = load_config(Path("semantic/config/seed.yml"))
    shift = age_shift_for_date(date(2025, 10, 1), cfg)
    # magnitude 0.2 意味着漂移期均值年龄 -0.2 * age_std = -1.6 岁
    assert shift < 0
    assert abs(shift) > 1.0


def test_income_shift_applied_after_event():
    """seed.yml 有 income_level 事件，驱动应可识别."""
    from xs_abi.data.rules.drift import income_shift_for_date
    cfg = load_config(Path("semantic/config/seed.yml"))
    shift_before = income_shift_for_date(date(2025, 7, 1), cfg)
    shift_after = income_shift_for_date(date(2025, 10, 1), cfg)
    assert shift_before == 0.0
    assert shift_after < 0  # magnitude 正，shift 为负


def test_age_shift_ignores_income_event():
    """age_shift_for_date 只应响应 variable=age 的事件."""
    from xs_abi.data.rules.drift import age_shift_for_date
    cfg = load_config(Path("semantic/config/seed.yml"))
    # 验证：2025-10-01 (age 和 income 事件都已触发)
    # age_shift 绝对值应为 |-0.2 × 8| = 1.6 (只含 age 事件贡献，不掺 income)
    shift = age_shift_for_date(date(2025, 10, 1), cfg)
    assert abs(shift + 1.6) < 1e-9
