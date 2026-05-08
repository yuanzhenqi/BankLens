"""反欺诈识别量：COUNT(*) FROM dwd_fraud_detection."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="fraud_detection_count",
    table="dwd_fraud_detection",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="detection_date",
    valid_filter_keys=("fraud_type", "is_flagged"),
    valid_dimensions=("fraud_type", "is_flagged"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
