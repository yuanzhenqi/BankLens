"""客户数：COUNT(DISTINCT cust_id) FROM dim_customer.

含派生 dim age_bin —— 通过 MetricSpec.dim_expressions 让 _builder.build_sql 拼 CASE WHEN.
派生 dim 在 dimensions 出现时，SELECT 里用 expression AS 别名；GROUP BY 用别名.
"""
from __future__ import annotations

from types import MappingProxyType

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import CUSTOMER_FILTER_VALUES

_AGE_BIN_EXPR = (
    "CASE WHEN age < 25 THEN '<25' "
    "WHEN age < 35 THEN '25-35' "
    "WHEN age < 45 THEN '35-45' "
    "WHEN age < 55 THEN '45-55' "
    "ELSE '55+' END"
)

_SPEC = MetricSpec(
    name="customer_count",
    table="dim_customer",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=(),
    time_col="register_date",
    valid_filter_keys=("gender", "income_level", "credit_score_bin", "province", "city"),
    valid_dimensions=("age_bin", "gender", "province", "city", "income_level", "credit_score_bin", "tag_group"),
    valid_filter_values=CUSTOMER_FILTER_VALUES,
    dim_expressions=MappingProxyType({
        "age_bin": _AGE_BIN_EXPR,
    }),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
