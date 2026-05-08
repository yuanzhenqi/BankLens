"""Seed 配置加载器，支持 Pydantic 校验."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DefaultHazard(_Base):
    base_saturation_mob: int = Field(gt=0)
    peak_level: float = Field(gt=0, lt=1)
    score_bin_multipliers: list[float] = Field(min_length=5, max_length=5)
    product_multipliers: dict[str, float]
    channel_multipliers: dict[str, float]


class PsiDriftEvent(_Base):
    variable: str
    event_date: date
    magnitude: float


class ModelDecayEvent(_Base):
    model: str
    start_date: date
    ks_start: float = Field(ge=0, le=1)
    ks_end: float = Field(ge=0, le=1)
    duration_days: int = Field(gt=0)


class CollectionTransition(_Base):
    m1_to_m2: float = Field(ge=0, le=1)
    m2_to_m3: float = Field(ge=0, le=1)
    recovery_rate: dict[str, float]


class TemporalPatterns(_Base):
    q4_apply_boost: float = Field(gt=0)
    spring_festival_pre_boost: float = Field(gt=0)
    spring_festival_post_drop: float = Field(gt=0, le=1)
    weekend_apply_drop: float = Field(gt=0)
    spring_festival_dates: list[date]


class CustomerConfig(_Base):
    age_mean: int = Field(ge=18, le=70)
    age_std: int = Field(gt=0)
    gender_ratio: tuple[float, float]
    income_levels: list[str]
    income_weights: list[float]
    cities: list[tuple[str, str]]
    tags: dict[str, list[str]]

    @model_validator(mode="after")
    def _check_distributions(self) -> "CustomerConfig":
        if abs(sum(self.gender_ratio) - 1.0) > 1e-6:
            raise ValueError("gender_ratio 必须和为 1.0")
        if abs(sum(self.income_weights) - 1.0) > 1e-6:
            raise ValueError("income_weights 必须和为 1.0")
        if len(self.income_weights) != len(self.income_levels):
            raise ValueError("income_weights 长度必须等于 income_levels 长度")
        return self


class ProductConfig(_Base):
    product_type: str
    product_name: str
    product_category: str
    term_months: int = Field(gt=0)
    rate_range: str


class CreditGrantConfig(_Base):
    grant_probabilities: dict[str, float]
    score_multiplier: list[float] = Field(min_length=5, max_length=5)
    status_distribution: dict[str, float]
    base_limits: dict[str, dict[str, float]]
    expire_days: int = 730

    @model_validator(mode="after")
    def _check(self) -> "CreditGrantConfig":
        expected_statuses = {"ACTIVE", "EXPIRED", "FROZEN"}
        if set(self.status_distribution) != expected_statuses:
            raise ValueError(
                f"status_distribution keys 必须为 {expected_statuses}，"
                f"实际为 {set(self.status_distribution)}"
            )
        if abs(sum(self.status_distribution.values()) - 1.0) > 1e-6:
            raise ValueError("status_distribution 必须和为 1.0")
        for p, v in self.grant_probabilities.items():
            if not 0 <= v <= 1:
                raise ValueError(f"grant_probabilities[{p}]={v} 超界")
        return self


class SeedConfig(_Base):
    seed: int
    date_start: date
    date_end: date
    customer_count: int = Field(gt=0)
    apply_count: int = Field(gt=0)
    approval_rate: float = Field(ge=0, le=1)
    default_hazard: DefaultHazard
    psi_drift_events: list[PsiDriftEvent]
    model_decay: list[ModelDecayEvent]
    collection_transition: CollectionTransition
    temporal_patterns: TemporalPatterns
    customer: CustomerConfig
    products: list[ProductConfig]
    regions: dict[str, list[str]]
    credit_grant: CreditGrantConfig

    @model_validator(mode="after")
    def _check_date_range(self) -> "SeedConfig":
        if self.date_end <= self.date_start:
            raise ValueError("date_end 必须晚于 date_start")
        return self

    @model_validator(mode="after")
    def _check_credit_grant_levels(self) -> "SeedConfig":
        unknown = set(self.credit_grant.base_limits) - set(self.customer.income_levels)
        if unknown:
            raise ValueError(
                f"credit_grant.base_limits 包含未知 income_level: {unknown}"
            )
        return self


def load_config(path: Path) -> SeedConfig:
    """Parse YAML at path and return a validated SeedConfig."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SeedConfig.model_validate(raw)
