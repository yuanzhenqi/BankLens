"""Domain.metric_groups 字段（声明 metric 主题分组）."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from xs_abi.semantic.models import (
    BusinessRule,
    Datasource,
    Dimension,
    DimensionSource,
    Domain,
    Entity,
    Field,
    Metric,
)


def _minimal_domain(metric_groups=None):
    """构造最小 Domain 用于测试."""
    kwargs = dict(
        domain="test",
        owner="x@x",
        version="1.0",
        description="test",
        entities=[Entity(name="e1", primary_key="id")],
        datasources=[Datasource(
            name="ds1", type="duckdb", entity="e1", grain="row",
            fields=[Field(name="id", type="string")],
        )],
        dimensions=[],
        metrics=[],
        joins=[],
        business_rules=[],
    )
    if metric_groups is not None:
        kwargs["metric_groups"] = metric_groups
    return Domain(**kwargs)


def test_metric_groups_default_empty():
    """metric_groups 默认空 dict."""
    d = _minimal_domain()
    assert d.metric_groups == {}


def test_metric_groups_with_values():
    """metric_groups 接受 {group_name: [metric_name, ...]}."""
    d = _minimal_domain(metric_groups={
        "lending_overview": ["new_loan_amount", "principal_balance"],
        "asset_quality_overview": ["overdue_rate_m3"],
    })
    assert d.metric_groups["lending_overview"] == [
        "new_loan_amount", "principal_balance"
    ]
    assert d.metric_groups["asset_quality_overview"] == ["overdue_rate_m3"]


def test_metric_groups_rejects_non_dict():
    """metric_groups 必须是 dict[str, list[str]]."""
    with pytest.raises(ValidationError):
        _minimal_domain(metric_groups="not a dict")
