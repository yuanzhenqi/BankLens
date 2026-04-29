"""模型 PSI：AVG(psi) FROM dws_model_monitor_daily.

类比 model_ks（Task 17），通过 dim/filter 显式传 model_name；不硬编默认值.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import MODEL_MONITOR_FILTER_VALUES

_SPEC = MetricSpec(
    name="model_psi",
    table="dws_model_monitor_daily",
    agg_expr="AVG(psi)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=("model_name",),
    valid_filter_values=MODEL_MONITOR_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
