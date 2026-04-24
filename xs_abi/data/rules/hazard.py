"""Vintage 违约 hazard 模型.

Phase 1 简化：`default_hazard` 返回每月"进入违约状态"的边际概率，
不区分 M1/M2/M3 转移链路。迁移率和催回率在 Task 13 贷款生命周期
仿真中单独应用（通过 CollectionTransition 参数）。
"""
from __future__ import annotations

import math

from xs_abi.data.config import SeedConfig

_SCORE_BIN_RANGE = range(5)


def default_hazard(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """返回该 loan 在 MOB=mob 月"进入违约状态"的边际月度概率.

    数学形式：base(mob) * score_mult * product_mult * channel_mult
    其中 base(mob) = peak_level * (1 - exp(-mob / saturation_mob))

    语义约定：
    - MOB 0 的 base=0，即假设放款当月不发违约（Phase 1 简化，不建模首逾 FPD）
    - 返回值代表"当月新进入 overdue 状态"的概率，不是累积

    Raises:
        ValueError: score_bin 不在 [0,5) 或 mob < 0
        KeyError: product 或 channel 未在 config 中登记
    """
    if mob < 0:
        raise ValueError(f"mob 必须 >= 0，收到 {mob}")
    if score_bin not in _SCORE_BIN_RANGE:
        raise ValueError(f"score_bin 必须在 [0,5)，收到 {score_bin}")
    h = cfg.default_hazard
    base = h.peak_level * (1 - math.exp(-mob / h.base_saturation_mob))
    score_mult = h.score_bin_multipliers[score_bin]
    product_mult = h.product_multipliers[product]
    channel_mult = h.channel_multipliers[channel]
    return base * score_mult * product_mult * channel_mult


def cumulative_default_rate(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """该 loan 到 MOB=mob 为止累积至少进入过一次违约的概率.

    = 1 - 连乘(1 - monthly_hazard)，for m in 1..mob

    注意：MOB 0 不纳入（origination 月硬编码 hazard=0），从 MOB 1 开始累乘。
    """
    survival = 1.0
    for m in range(1, mob + 1):
        h = default_hazard(mob=m, score_bin=score_bin, product=product, channel=channel, cfg=cfg)
        survival *= 1.0 - h
    return 1.0 - survival
