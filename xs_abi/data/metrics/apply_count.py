"""申请数：COUNT(*) FROM dwd_loan_apply."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="apply_count",
    table="dwd_loan_apply",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "apply_status"),
    valid_dimensions=("product_type", "channel", "apply_status"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
