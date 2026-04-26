"""催收回收率：AVG(exit_reason='recovered' ? 1 : 0)，按 enter_stage 拆分."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import COLLECTION_FILTER_VALUES

_SPEC = MetricSpec(
    name="collection_recovery_rate",
    table="dwd_collection_case",
    agg_expr="AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)",
    default_where=(),
    time_col="enter_date",
    valid_filter_keys=("enter_stage",),
    valid_dimensions=("enter_stage",),
    valid_filter_values=COLLECTION_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
