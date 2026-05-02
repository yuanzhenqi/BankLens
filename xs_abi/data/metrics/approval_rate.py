"""审批通过率：SUM(APPROVED) / SUM(已结) where 已结 ≠ PENDING.

迁移至 dwm_application（Phase 4f），新增 region/income_level/age_bin/score_bin 维度.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="approval_rate",
    table="dwm_application",
    agg_expr=(
        "SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "score_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
