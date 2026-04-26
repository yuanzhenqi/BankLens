"""新增放款金额：SUM(loan_amount) where stat_date = disbursement_date.

注意：time_col 是 disbursement_date，不是 stat_date.
default_where 含 stat_date = disbursement_date 防止重复计数.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="new_loan_amount",
    table="dws_loan_daily_snapshot",
    agg_expr="SUM(loan_amount)",
    default_where=("stat_date = disbursement_date",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region"),
    valid_dimensions=("product_type", "channel", "region"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
