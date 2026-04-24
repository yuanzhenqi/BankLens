from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from xs_abi.data.config import SeedConfig, load_config


def test_load_real_config():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert cfg.seed == 42
    assert cfg.date_start == date(2024, 7, 1)
    assert cfg.date_end == date(2026, 4, 22)
    assert cfg.customer_count == 10_000
    assert cfg.default_hazard.peak_level == pytest.approx(0.004)
    assert len(cfg.products) == 3


def test_multipliers_have_three_products():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert set(cfg.default_hazard.product_multipliers.keys()) == {"CC", "CL", "AUTO"}


def test_collection_recovery_rate_sums_sensibly():
    cfg = load_config(Path("semantic/config/seed.yml"))
    r = cfg.collection_transition.recovery_rate
    assert r["M1"] > r["M2"] > r["M3"]  # 业务规律：M1 催回最易
