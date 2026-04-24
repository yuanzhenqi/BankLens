from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.data.config import SeedConfig, load_config
from xs_abi.data.rules.hazard import default_hazard, cumulative_default_rate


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


def test_cumulative_default_rate_at_mob_12_in_business_range(cfg: SeedConfig):
    """对中等客群 + CL + app，MOB 12 累积违约率应在 2%~5% 之间."""
    rate = cumulative_default_rate(mob=12, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert 0.02 <= rate <= 0.05


def test_hazard_multiplicative(cfg: SeedConfig):
    """hazard = base × score × product × channel — not additive.
    对比两个 score_bin 的比值应严格等于它们的 multipliers 比值."""
    base_case = default_hazard(mob=6, score_bin=2, product="CL", channel="app", cfg=cfg)
    worst_case = default_hazard(mob=6, score_bin=4, product="CL", channel="third_party", cfg=cfg)
    s_ratio = cfg.default_hazard.score_bin_multipliers[4] / cfg.default_hazard.score_bin_multipliers[2]
    c_ratio = cfg.default_hazard.channel_multipliers["third_party"] / cfg.default_hazard.channel_multipliers["app"]
    expected_ratio = s_ratio * c_ratio
    assert abs(worst_case / base_case - expected_ratio) < 1e-9


def test_hazard_monotonic_in_channel(cfg: SeedConfig):
    """branch < app < third_party，对应 channel_multipliers 的排序."""
    h_branch = default_hazard(mob=12, score_bin=2, product="CL", channel="branch", cfg=cfg)
    h_app = default_hazard(mob=12, score_bin=2, product="CL", channel="app", cfg=cfg)
    h_tp = default_hazard(mob=12, score_bin=2, product="CL", channel="third_party", cfg=cfg)
    assert h_branch < h_app < h_tp


def test_hazard_monotonic_in_product(cfg: SeedConfig):
    """AUTO < CC < CL，对应 product_multipliers 的排序."""
    h_auto = default_hazard(mob=12, score_bin=2, product="AUTO", channel="app", cfg=cfg)
    h_cc = default_hazard(mob=12, score_bin=2, product="CC", channel="app", cfg=cfg)
    h_cl = default_hazard(mob=12, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert h_auto < h_cc < h_cl


def test_hazard_rejects_invalid_score_bin(cfg: SeedConfig):
    """score_bin=-1 或 5 必须 raise ValueError，不允许静默索引到错误 bin."""
    with pytest.raises(ValueError):
        default_hazard(mob=6, score_bin=-1, product="CL", channel="app", cfg=cfg)
    with pytest.raises(ValueError):
        default_hazard(mob=6, score_bin=5, product="CL", channel="app", cfg=cfg)


def test_hazard_rejects_negative_mob(cfg: SeedConfig):
    with pytest.raises(ValueError):
        default_hazard(mob=-1, score_bin=2, product="CL", channel="app", cfg=cfg)
