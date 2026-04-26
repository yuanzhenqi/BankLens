"""模型 v2 KS：AVG(ks)；用户没传 model_name filter 时跨所有模型聚合.

valid_dimensions 为空 — KS 不可按业务维度拆分.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="model_v2_ks",
    table="dws_model_monitor_daily",
    agg_expr="AVG(ks)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=(),  # 不可拆维度
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
