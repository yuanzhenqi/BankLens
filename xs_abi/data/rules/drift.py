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


def income_shift_for_date(d: date, cfg: SeedConfig) -> float:
    """返回 d 当天 income_level 的分档漂移量（单位：档位，正值=更高，负值=更低）.

    magnitude 语义：新客群 income 均值低 (magnitude) 档.
    和 age_shift_for_date 是对称实现，消费方（Task 12 features 生成器）按需使用.
    """
    shift = 0.0
    for ev in cfg.psi_drift_events:
        if ev.variable == "income_level" and d >= ev.event_date:
            shift += -ev.magnitude
    return shift
