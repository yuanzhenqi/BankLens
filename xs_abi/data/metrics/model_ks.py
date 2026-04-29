"""模型 KS：AVG(ks) FROM dws_model_monitor_daily.

改造自原 model_v2_ks（已删除）：
- model_name 解耦为 dim/filter，不再硬编 model_v2
- 用户显式 filter model_name='model_v2' 才返回该模型，不传则返回所有模型聚合
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import MODEL_MONITOR_FILTER_VALUES

_SPEC = MetricSpec(
    name="model_ks",
    table="dws_model_monitor_daily",
    agg_expr="AVG(ks)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=("model_name",),
    valid_filter_values=MODEL_MONITOR_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
