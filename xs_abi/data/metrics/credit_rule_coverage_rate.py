"""规则覆盖率：走过规则评估的决策数 / 总决策数.

分子：rule_hit IS NOT NULL AND rule_hit <> ''（有命中规则的决策）。
分母：COUNT(*)（全部决策）。
语义上与 strategy_hit_rate 相似，但基于 dwd_strategy_decision 的 rule_hit 字段计算，
专门衡量授信规则覆盖面，而非策略链路覆盖面。
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="credit_rule_coverage_rate",
    table="dwd_strategy_decision",
    agg_expr=(
        "SUM(CASE WHEN rule_hit IS NOT NULL AND rule_hit <> '' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="decision_date",
    valid_filter_keys=(),
    valid_dimensions=(),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
