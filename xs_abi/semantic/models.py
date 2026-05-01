"""Semantic layer Pydantic v2 models."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field as PydField, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True,
    )


class Entity(_Base):
    name: str
    primary_key: str
    description: str = ""
    synonyms: list[str] = PydField(default_factory=list)


class Field(_Base):
    name: str
    type: str
    description: str = ""
    business_note: str = ""
    pii: bool = False


class Datasource(_Base):
    name: str
    type: Literal["hive", "spark", "duckdb"]
    entity: str
    description: str = ""
    grain: str = ""
    fields: list[Field]


class DimensionValue(_Base):
    value: str
    label: str = ""
    aliases: list[str] = PydField(default_factory=list)


class DimensionSource(_Base):
    datasource: str
    field: str | None = None
    expression: str | None = None

    @model_validator(mode="after")
    def _check_field_or_expression(self) -> "DimensionSource":
        if not self.field and not self.expression:
            raise ValueError(
                "DimensionSource 必须提供 field 或 expression 之一"
            )
        if self.field and self.expression:
            raise ValueError(
                "DimensionSource 的 field 和 expression 不能同时提供"
            )
        return self


class Dimension(_Base):
    name: str
    label: str
    synonyms: list[str] = PydField(default_factory=list)
    source: DimensionSource
    type: Literal["categorical", "time", "numerical"]
    values: list[DimensionValue] = PydField(default_factory=list)
    grains: list[str] = PydField(default_factory=list)
    default_grain: str = ""


class MetricExpr(_Base):
    sql: str
    datasource: str


class AmbiguityFlag(_Base):
    term: str
    reason: str
    clarify_with: str


class Metric(_Base):
    name: str
    label: str
    description: str = ""
    synonyms: list[str] = PydField(default_factory=list)
    ambiguity_flags: list[AmbiguityFlag] = PydField(default_factory=list)
    type: Literal["simple", "ratio", "cohort", "stability", "transition"]
    # simple
    sql: str | None = None
    datasource: str | None = None
    # ratio
    numerator: MetricExpr | None = None
    denominator: MetricExpr | None = None
    # cohort / stability / transition
    sql_template: str | None = None
    requires_params: list[str] = PydField(default_factory=list)
    # 通用
    format: Literal["number", "percent", "currency"] = "number"
    precision: int = 2
    default_filters: list[str] = PydField(default_factory=list)
    valid_dimensions: list[str] = PydField(default_factory=list)
    valid_grains: list[str] = PydField(default_factory=list)
    default_grain: str = ""
    owner: str = ""
    certified: bool   # 必须显式声明 true/false（避免遗漏 governance 字段）
    version: str
    business_rules: list[str] = PydField(default_factory=list)
    examples: list[dict] = PydField(default_factory=list)

    @model_validator(mode="after")
    def _check_type_consistency(self) -> "Metric":
        if self.type == "simple":
            if not self.sql or not self.datasource:
                raise ValueError(f"metric {self.name}: simple 需要 sql + datasource")
            if self.numerator or self.denominator or self.sql_template:
                raise ValueError(
                    f"metric {self.name}: simple 不应有 numerator/denominator/sql_template"
                )
        elif self.type == "ratio":
            if not self.numerator or not self.denominator:
                raise ValueError(f"metric {self.name}: ratio 需要 numerator + denominator")
            if self.sql or self.datasource or self.sql_template:
                raise ValueError(
                    f"metric {self.name}: ratio 不应有 sql/datasource/sql_template"
                )
        elif self.type in ("cohort", "stability", "transition"):
            if not self.sql_template:
                raise ValueError(f"metric {self.name}: {self.type} 需要 sql_template")
            if self.sql or self.datasource or self.numerator or self.denominator:
                raise ValueError(
                    f"metric {self.name}: {self.type} 不应有 sql/datasource/numerator/denominator"
                )
        return self


class JoinEnd(_Base):
    datasource: str
    field: str


class Join(_Base):
    name: str
    from_: JoinEnd = PydField(alias="from")
    to: JoinEnd
    type: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    description: str = ""


class BusinessRule(_Base):
    id: str
    text: str
    applies_to: list[str] = PydField(default_factory=list)


class Domain(_Base):
    domain: str
    owner: str
    version: str
    description: str
    entities: list[Entity]
    datasources: list[Datasource]
    dimensions: list[Dimension]
    metrics: list[Metric]
    joins: list[Join] = PydField(default_factory=list)
    business_rules: list[BusinessRule] = PydField(default_factory=list)
    metric_groups: dict[str, list[str]] = PydField(default_factory=dict)
