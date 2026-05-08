"""在线变量数：COUNT(*) FROM dim_feature_variable WHERE certified=TRUE.

支持按 data_source 切片（"申请表" / "外部征信" / "行内行为" / "派生计算"）。
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="feature_count",
    table="dim_feature_variable",
    agg_expr="COUNT(*)",
    default_where=("certified = TRUE",),
    time_col="effective_date",
    valid_filter_keys=("data_source", "data_type", "certified"),
    valid_dimensions=("data_source", "data_type"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
