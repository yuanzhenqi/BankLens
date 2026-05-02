"""在线模型数：COUNT(*) FROM dim_model WHERE status='ACTIVE'."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="model_active_count",
    table="dim_model",
    agg_expr="COUNT(*)",
    default_where=("status = 'ACTIVE'",),
    time_col="deploy_date",
    valid_filter_keys=("model_type", "status"),
    valid_dimensions=("model_type", "status"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
