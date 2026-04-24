"""PSI 漂移事件. 注入到 features 生成，模拟"新渠道上线导致客户画像漂移"."""
from __future__ import annotations

from datetime import date

from xs_abi.data.config import SeedConfig


def age_shift_for_date(d: date, cfg: SeedConfig) -> float:
    """返回 d 当天 age 变量相对 base 均值的漂移量（岁）.

    漂移事件在事件日期之后持续生效（模拟新渠道占比稳定提升）.
    magnitude 语义：新客户群 age 均值低 (magnitude × age_std) 岁.
    """
    shift = 0.0
    for ev in cfg.psi_drift_events:
        if ev.variable == "age" and d >= ev.event_date:
            shift += -ev.magnitude * cfg.customer.age_std
    return shift
