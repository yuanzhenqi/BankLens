from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.data.config import SeedConfig, load_config
from xs_abi.data.rules.hazard import default_hazard, cumulative_m3_rate


@pytest.fixture
def cfg() -> SeedConfig:
    return load_config(Path("semantic/config/seed.yml"))


def test_hazard_positive(cfg: SeedConfig):
    h = default_hazard(mob=6, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert h > 0


def test_hazard_monotonic_in_score_bin(cfg: SeedConfig):
    hs = [default_hazard(mob=6, score_bin=i, product="CL", channel="app", cfg=cfg) for i in range(5)]
    assert hs == sorted(hs)


def test_hazard_saturates_at_high_mob(cfg: SeedConfig):
    """MOB 24 的 hazard 比 MOB 6 高，但增幅远小于 MOB 6 vs MOB 0."""
    h0 = default_hazard(mob=0, score_bin=2, product="CL", channel="app", cfg=cfg)
    h6 = default_hazard(mob=6, score_bin=2, product="CL", channel="app", cfg=cfg)
    h24 = default_hazard(mob=24, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert h0 < h6 < h24
    assert (h24 - h6) < (h6 - h0)  # 饱和


def test_third_party_channel_worst(cfg: SeedConfig):
    h_branch = default_hazard(mob=12, score_bin=2, product="CL", channel="branch", cfg=cfg)
    h_tp = default_hazard(mob=12, score_bin=2, product="CL", channel="third_party", cfg=cfg)
    assert h_tp > h_branch


def test_cumulative_m3_rate_at_mob_12_in_business_range(cfg: SeedConfig):
    """对中等客群 + CL + app，MOB 12 累积 M3+ 率应在 2%~5% 之间."""
    rate = cumulative_m3_rate(mob=12, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert 0.02 <= rate <= 0.05
