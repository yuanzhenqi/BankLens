"""模型 v2 KS：AVG(ks) where model_name='model_v2'.

valid_dimensions 为空 — KS 不可按业务维度拆分.
metric 名带 v2 → 默认 model_name='model_v2'；用户显式传 model_name filter 则覆盖默认值.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_DEFAULT_MODEL = "model_v2"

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
    if "model_name" not in intent.filters:
        intent = intent.model_copy(
            update={"filters": {**intent.filters, "model_name": _DEFAULT_MODEL}}
        )
    return build_sql(_SPEC, intent)
