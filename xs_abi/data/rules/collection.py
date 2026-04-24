"""催收迁徙与催回概率模型."""
from __future__ import annotations

from typing import Literal

import numpy as np

from xs_abi.data.config import SeedConfig


Stage = Literal["M1", "M2", "M3"]
Outcome = Literal["recovered", "escalated", "charged_off"]


def simulate_case_outcome(stage: Stage, rng: np.random.Generator, cfg: SeedConfig) -> Outcome:
    """按阶段模拟一个催收案件的最终结果.

    Flow：
      先掷催回概率（按 stage 不同，M1 70% / M2 45% / M3 18%）.
      若未催回，M1/M2 掷迁徙概率进入下一阶段，否则核销；M3 未催回直接核销.
    """
    recovery_rate = cfg.collection_transition.recovery_rate[stage]
    if rng.random() < recovery_rate:
        return "recovered"
    if stage == "M1":
        if rng.random() < cfg.collection_transition.m1_to_m2:
            return "escalated"
        return "charged_off"
    if stage == "M2":
        if rng.random() < cfg.collection_transition.m2_to_m3:
            return "escalated"
        return "charged_off"
    return "charged_off"  # M3
