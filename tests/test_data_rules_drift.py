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
