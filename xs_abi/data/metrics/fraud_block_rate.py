"""反欺诈拦截率：is_flagged / total."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="fraud_block_rate",
    table="dwd_fraud_detection",
    agg_expr="SUM(CASE WHEN is_flagged THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(*), 0)",
    default_where=(),
    time_col="detection_date",
    valid_filter_keys=(),
    valid_dimensions=(),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
