"""D30+ 首逾率：first_fpd30_date 非空笔数 / 总笔数."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import DISBURSEMENT_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d30_rate",
    table="dwm_fpd",
    agg_expr=(
        "SUM(CASE WHEN first_fpd30_date IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=DISBURSEMENT_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
