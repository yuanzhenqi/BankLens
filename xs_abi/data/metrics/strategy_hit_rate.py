"""策略命中率：决策有 strategy_decision 的占比 (升 A 路径).

semantic 老定义在 dwd_strategy_decision 上算 rule_hit IS NOT NULL；
Phase 4f 改在 dwm_application 上算 strategy_decision IS NOT NULL —
两者口径相近：当 apply 走过策略链路时 strategy_decision 非空.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="strategy_hit_rate",
    table="dwm_application",
    agg_expr=(
        "SUM(CASE WHEN strategy_decision IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "region", "score_bin", "income_level", "age_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
