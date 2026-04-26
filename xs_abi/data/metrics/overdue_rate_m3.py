"""M3+ 逾期率：SUM(逾期 ≥ 90 天的本金) / SUM(总本金)，排除核销."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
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
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
