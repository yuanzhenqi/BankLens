"""申请数：COUNT(DISTINCT apply_id) FROM dwm_application."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="apply_count",
    table="dwm_application",
    agg_expr="COUNT(DISTINCT apply_id)",
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "apply_status", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "apply_status", "region", "income_level", "age_bin", "score_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
