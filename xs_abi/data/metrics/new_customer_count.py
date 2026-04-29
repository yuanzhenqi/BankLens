"""新客数：COUNT(*) FROM dim_customer where register_date in [start, end].

复用 customer_count.py 的 _AGE_BIN_EXPR 派生表达式.
time_col=register_date 让 caller 传入 time_range 时过滤新注册客户.
"""
from __future__ import annotations

from types import MappingProxyType

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import CUSTOMER_FILTER_VALUES
from xs_abi.data.metrics.customer_count import _AGE_BIN_EXPR

_SPEC = MetricSpec(
    name="new_customer_count",
    table="dim_customer",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="register_date",
    valid_filter_keys=("gender", "income_level", "province", "city"),
    valid_dimensions=("age_bin", "gender", "province", "city", "income_level", "register_date"),
    valid_filter_values=CUSTOMER_FILTER_VALUES,
    dim_expressions=MappingProxyType({
        "age_bin": _AGE_BIN_EXPR,
    }),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
