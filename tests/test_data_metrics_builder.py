"""共享 SQL builder."""
from __future__ import annotations

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import (
    MetricSpec,
    UnsupportedDimensions,
    build_sql,
)


def _spec_overdue() -> MetricSpec:
    """fixture：用于测试 builder 的可代表性 spec（loan 表 ratio 类）."""
    return MetricSpec(
        name="overdue_rate_m3",
        table="dws_loan_daily_snapshot",
        agg_expr=(
            "SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)"
            " / NULLIF(SUM(principal_balance), 0)"
        ),
        default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
        time_col="stat_date",
        valid_filter_keys=("product_type", "channel", "region"),
        valid_dimensions=("product_type", "channel", "region"),
    )


def test_metric_spec_is_frozen_dataclass():
    spec = _spec_overdue()
    with pytest.raises(Exception):  # FrozenInstanceError 或 AttributeError 都算
        spec.name = "x"


def test_unsupported_dimensions_is_exception():
    e = UnsupportedDimensions("test")
    assert isinstance(e, Exception)
    assert str(e) == "test"
