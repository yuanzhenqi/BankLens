"""平均欺诈分."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="fraud_score_avg",
    table="dwd_fraud_detection",
    agg_expr="AVG(fraud_score)",
    default_where=(),
    time_col="detection_date",
    valid_filter_keys=("fraud_type", "is_flagged"),
    valid_dimensions=("fraud_type", "is_flagged"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
