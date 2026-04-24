"""Vintage 违约 hazard 模型."""
from __future__ import annotations

import math

from xs_abi.data.config import SeedConfig


def default_hazard(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """返回该 loan 在 MOB=mob 月新增违约的月度 hazard（非累积）.

    数学形式：base(mob) * score_mult * product_mult * channel_mult
    base(mob) = peak_level * (1 - exp(-mob / saturation_mob))
    """
    h = cfg.default_hazard
    base = h.peak_level * (1 - math.exp(-mob / h.base_saturation_mob))
    score_mult = h.score_bin_multipliers[score_bin]
    product_mult = h.product_multipliers[product]
    channel_mult = h.channel_multipliers[channel]
    return base * score_mult * product_mult * channel_mult


def cumulative_m3_rate(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """Simulate 累积 M3+ 率：连乘 1 - hazard, 1 - 幸存率.

    这是近似算法，用作验证 vintage 曲线合理性.
    """
    survival = 1.0
    for m in range(mob + 1):
        h = default_hazard(mob=m, score_bin=score_bin, product=product, channel=channel, cfg=cfg)
        survival *= 1.0 - h
    return 1.0 - survival
