"""在贷余额：SUM(本金余额)，排除核销."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="principal_balance",
    table="dws_loan_daily_snapshot",
    agg_expr="SUM(principal_balance)",
    default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
    time_col="stat_date",
    valid_filter_keys=("product_type", "channel", "region"),
    valid_dimensions=("product_type", "channel", "region"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
