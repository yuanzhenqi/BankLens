"""build_sql 在派生 dim 上使用 expression 替代字段名."""
from __future__ import annotations

from types import MappingProxyType

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import (
    MetricSpec,
    UnsupportedDimensions,
    build_sql,
)


def test_build_sql_with_expression_dim():
    """派生 dim age_bin 在 SELECT 和 GROUP BY 都用 CASE 表达式 AS 别名."""
    spec = MetricSpec(
        name="customer_count",
        table="dim_customer",
        agg_expr="COUNT(DISTINCT cust_id)",
        time_col="register_date",
        valid_filter_keys=(),
        valid_dimensions=("age_bin",),
        dim_expressions=MappingProxyType({
            "age_bin": (
                "CASE WHEN age < 25 THEN '<25' "
                "WHEN age < 35 THEN '25-35' "
                "ELSE '35+' END"
            ),
        }),
    )
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["age_bin"],
    )
    sql = build_sql(spec, intent)
    assert "CASE WHEN age < 25" in sql
    assert "AS age_bin" in sql
    assert "GROUP BY age_bin" in sql
    assert "ORDER BY age_bin" in sql


def test_build_sql_without_expression_uses_field_name():
    """无 expression 的现有 dim 沿用字段名，不影响向后兼容."""
    spec = MetricSpec(
        name="overdue_rate_m3",
        table="dws_loan_daily_snapshot",
        agg_expr="SUM(principal_balance)",
        time_col="stat_date",
        valid_filter_keys=("product_type",),
        valid_dimensions=("product_type",),
    )
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        dimensions=["product_type"],
    )
    sql = build_sql(spec, intent)
    assert "product_type" in sql
    assert "CASE WHEN" not in sql  # 没有派生表达式
    assert "GROUP BY product_type" in sql
