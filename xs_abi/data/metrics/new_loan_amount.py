"""新增放款金额：SUM(disbursement_amount) FROM dwm_disbursement (Phase 4f 迁移)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import DISBURSEMENT_FILTER_VALUES

_SPEC = MetricSpec(
    name="new_loan_amount",
    table="dwm_disbursement",
    agg_expr="SUM(disbursement_amount)",
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=DISBURSEMENT_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
