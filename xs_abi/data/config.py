"""Seed 配置加载器，支持 Pydantic 校验."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DefaultHazard(_B):
    base_saturation_mob: int
    peak_level: float
    score_bin_multipliers: list[float]
    product_multipliers: dict[str, float]
    channel_multipliers: dict[str, float]


class PsiDriftEvent(_B):
    variable: str
    event_date: date
    magnitude: float


class ModelDecayEvent(_B):
    model: str
    start_date: date
    ks_start: float
    ks_end: float
    duration_days: int


class CollectionTransition(_B):
    m1_to_m2: float
    m2_to_m3: float
    recovery_rate: dict[str, float]


class TemporalPatterns(_B):
    q4_apply_boost: float
    spring_festival_pre_boost: float
    weekend_apply_drop: float


class CustomerConfig(_B):
    age_mean: int
    age_std: int
    gender_ratio: list[float]
    income_levels: list[str]
    income_weights: list[float]
    cities: list[list[str]]
    tags: dict[str, list[str]]


class ProductConfig(_B):
    product_type: str
    product_name: str
    product_category: str
    term_months: int
    rate_range: str


class SeedConfig(_B):
    seed: int
    date_start: date
    date_end: date
    customer_count: int
    apply_count: int
    approval_rate: float
    default_hazard: DefaultHazard
    psi_drift_events: list[PsiDriftEvent]
    model_decay: list[ModelDecayEvent]
    collection_transition: CollectionTransition
    temporal_patterns: TemporalPatterns
    customer: CustomerConfig
    products: list[ProductConfig]
    regions: dict[str, list[str]]


def load_config(path: Path) -> SeedConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SeedConfig.model_validate(raw)
