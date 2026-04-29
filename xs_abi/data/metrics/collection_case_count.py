"""催收案件数：COUNT(*) FROM dwd_collection_case."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import COLLECTION_FILTER_VALUES

_SPEC = MetricSpec(
    name="collection_case_count",
    table="dwd_collection_case",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="enter_date",
    valid_filter_keys=("enter_stage", "product_type"),
    valid_dimensions=("enter_stage", "product_type"),
    valid_filter_values=COLLECTION_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
