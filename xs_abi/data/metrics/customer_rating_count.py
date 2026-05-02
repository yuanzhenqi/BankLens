"""各评级客户数（按当前 effective 评级）.

仅 expire_date IS NULL 的行（当前生效评级），COUNT(DISTINCT cust_id)。
支持按 grade / product_type / model_name 拆分。

注：语义维度名为 rating_grade，表列名为 grade，
通过 dim_expressions 映射。
"""
from __future__ import annotations

from types import MappingProxyType

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="customer_rating_count",
    table="dwd_customer_rating",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=("expire_date IS NULL",),
    time_col="rated_at",
    valid_filter_keys=("grade", "product_type", "model_name"),
    valid_dimensions=("rating_grade", "product_type", "model_name"),
    # 语义维度 rating_grade → 实际列 grade
    dim_expressions=MappingProxyType({"rating_grade": "grade"}),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
