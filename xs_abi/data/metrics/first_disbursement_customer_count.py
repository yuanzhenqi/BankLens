"""首次放款客户数：COUNT(DISTINCT cust_id) WHERE is_first_loan=TRUE."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import DISBURSEMENT_FILTER_VALUES

_SPEC = MetricSpec(
    name="first_disbursement_customer_count",
    table="dwm_disbursement",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=("is_first_loan = TRUE",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=DISBURSEMENT_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
