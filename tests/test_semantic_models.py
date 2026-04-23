from __future__ import annotations

import pytest
from pydantic import ValidationError

from xs_abi.semantic.models import (
    Domain,
    Entity,
    Datasource,
    Field,
    Dimension,
    DimensionValue,
    Metric,
    MetricExpr,
    Join,
)


def test_entity_requires_primary_key():
    e = Entity(name="loan", primary_key="loan_id", description="贷款")
    assert e.name == "loan"
    with pytest.raises(ValidationError):
        Entity(name="loan")  # 缺 primary_key


def test_field_pii_default_false():
    f = Field(name="cust_id", type="string")
    assert f.pii is False


def test_dimension_value_aliases_default_empty():
    v = DimensionValue(value="CL", label="消费贷")
    assert v.aliases == []


def test_metric_ratio_requires_num_and_denom():
    m = Metric(
        name="overdue_rate_m3",
        label="M3+ 逾期率",
        type="ratio",
        numerator=MetricExpr(sql="SUM(x)", datasource="t"),
        denominator=MetricExpr(sql="SUM(y)", datasource="t"),
        format="percent",
        certified=True,
        version="1.0",
    )
    assert m.type == "ratio"

    with pytest.raises(ValidationError):
        Metric(
            name="bad",
            label="bad",
            type="ratio",
            numerator=MetricExpr(sql="SUM(x)", datasource="t"),
            # 缺 denominator
            format="percent",
            certified=True,
            version="1.0",
        )


def test_metric_simple_requires_sql_only():
    m = Metric(
        name="total_loan",
        label="总放款",
        type="simple",
        sql="SUM(amount)",
        datasource="t",
        format="number",
        certified=True,
        version="1.0",
    )
    assert m.sql == "SUM(amount)"


def test_domain_full_structure():
    d = Domain(
        domain="asset_quality",
        owner="risk@bank.com",
        version="1.0.0",
        description="资产质量",
        entities=[Entity(name="loan", primary_key="loan_id", description="贷款")],
        datasources=[
            Datasource(
                name="dws_loan_daily_snapshot",
                type="duckdb",
                entity="loan",
                description="贷款快照",
                fields=[
                    Field(name="loan_id", type="string"),
                    Field(name="overdue_days", type="int"),
                ],
            )
        ],
        dimensions=[],
        metrics=[],
        joins=[],
        business_rules=[],
    )
    assert d.domain == "asset_quality"
    assert len(d.entities) == 1


def test_metric_simple_missing_sql_raises():
    with pytest.raises(ValidationError):
        Metric(
            name="s", label="s", type="simple",
            datasource="t",  # 缺 sql
            format="number", certified=True, version="1.0",
        )


def test_metric_cohort_requires_sql_template():
    with pytest.raises(ValidationError):
        Metric(
            name="c", label="c", type="cohort",
            format="number", certified=True, version="1.0",
        )


def test_metric_stability_requires_sql_template():
    with pytest.raises(ValidationError):
        Metric(
            name="p", label="p", type="stability",
            format="number", certified=True, version="1.0",
        )


def test_metric_transition_requires_sql_template():
    with pytest.raises(ValidationError):
        Metric(
            name="t", label="t", type="transition",
            format="number", certified=True, version="1.0",
        )


def test_metric_simple_forbids_numerator():
    with pytest.raises(ValidationError):
        Metric(
            name="s", label="s", type="simple",
            sql="SUM(x)", datasource="t",
            numerator=MetricExpr(sql="SUM(y)", datasource="t"),  # 不应该有
            format="number", certified=True, version="1.0",
        )


def test_metric_ratio_forbids_sql():
    with pytest.raises(ValidationError):
        Metric(
            name="r", label="r", type="ratio",
            numerator=MetricExpr(sql="SUM(x)", datasource="t"),
            denominator=MetricExpr(sql="SUM(y)", datasource="t"),
            sql="SELECT 1",  # 不应该有
            format="percent", certified=True, version="1.0",
        )


def test_metric_cohort_forbids_sql():
    with pytest.raises(ValidationError):
        Metric(
            name="c2", label="c2", type="cohort",
            sql_template="SELECT {{event_date}}",
            sql="SELECT 1",  # 不应该有
            format="number", certified=True, version="1.0",
        )


def test_join_populate_by_name_allows_from_kwarg():
    """Join 应同时支持 from_=... 和 from=... 两种构造方式."""
    from xs_abi.semantic.models import JoinEnd
    j1 = Join(
        name="j1",
        from_=JoinEnd(datasource="a", field="x"),
        to=JoinEnd(datasource="b", field="y"),
        type="many_to_one",
    )
    # model_dump with by_alias should emit "from" key
    dumped = j1.model_dump(by_alias=True)
    assert "from" in dumped
    # Round-trip should work
    j2 = Join.model_validate(dumped)
    assert j2.name == "j1"
