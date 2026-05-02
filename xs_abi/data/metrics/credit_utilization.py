"""授信使用率：SUM(used_amount) / SUM(credit_limit) FROM dwm_credit_line."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import DISBURSEMENT_FILTER_VALUES

_SPEC = MetricSpec(
    name="credit_utilization",
    table="dwm_credit_line",
    agg_expr=(
        "SUM(used_amount) * 1.0"
        " / NULLIF(SUM(credit_limit), 0)"
    ),
    default_where=("status = 'ACTIVE'",),
    time_col="grant_date",
    valid_filter_keys=("product_type", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=DISBURSEMENT_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
