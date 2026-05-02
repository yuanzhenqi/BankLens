"""在逾笔数：COUNT(*) FROM dwm_current_overdue WHERE is_currently_overdue."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import DISBURSEMENT_FILTER_VALUES

_SPEC = MetricSpec(
    name="current_overdue_count",
    table="dwm_current_overdue",
    agg_expr="COUNT(*)",
    default_where=("is_currently_overdue = TRUE",),
    time_col="snapshot_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin",
                       "overdue_stage_basic", "overdue_stage_fine"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender",
                      "overdue_stage_basic", "overdue_stage_fine"),
    valid_filter_values=DISBURSEMENT_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
