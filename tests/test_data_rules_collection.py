from __future__ import annotations

from pathlib import Path

import numpy as np

from xs_abi.data.config import load_config
from xs_abi.data.rules.collection import simulate_case_outcome


def test_m1_case_recovers_more_often():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    outcomes = [simulate_case_outcome("M1", rng, cfg) for _ in range(10_000)]
    recovered = sum(1 for o in outcomes if o == "recovered")
    # 期望 ≈ 70%
    assert 0.65 < recovered / 10_000 < 0.75


def test_m3_case_recovers_rarely():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    outcomes = [simulate_case_outcome("M3", rng, cfg) for _ in range(10_000)]
    recovered = sum(1 for o in outcomes if o == "recovered")
    assert 0.14 < recovered / 10_000 < 0.22


def test_m2_case_recovery_rate():
    """M2 催回约 45%."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    outcomes = [simulate_case_outcome("M2", rng, cfg) for _ in range(10_000)]
    recovered = sum(1 for o in outcomes if o == "recovered")
    assert 0.40 < recovered / 10_000 < 0.50
