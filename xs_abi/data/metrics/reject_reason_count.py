"""按拒绝原因看拒绝量：COUNT(*) FROM dwd_reject_reason."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="reject_reason_count",
    table="dwd_reject_reason",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="reject_date",
    valid_filter_keys=("reason_code",),
    valid_dimensions=("reason_code",),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
