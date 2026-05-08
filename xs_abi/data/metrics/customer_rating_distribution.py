"""各评级客户占比（distribution）.

使用子查询 + window function 方式计算，绕过 build_sql 的 GROUP BY 拼接冲突。

内层：SELECT grade, product_type, COUNT(*) AS cnt FROM dwd_customer_rating WHERE expire_date IS NULL GROUP BY ...
外层：SELECT ..., cnt * 1.0 / SUM(cnt) OVER () AS customer_rating_distribution

有效维度：rating_grade（→grade）、product_type。
不指定维度时只做 grade 分组（最小可用视图）。
"""
from __future__ import annotations

import re

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import UnsupportedDimensions

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_RE = re.compile(r"^[A-Za-z0-9_\-\.]+$")

# 语义维度名 → 实际列名
_DIM_MAP: dict[str, str] = {
    "rating_grade": "grade",
    "product_type": "product_type",
    "grade": "grade",
}
_VALID_DIMS = frozenset({"rating_grade", "product_type"})


def compose(intent: ParsedIntent) -> str:
    """手写两层 SQL 避免 window function 与 ORDER BY 冲突."""
    # 确定分组维度列
    inner_group_cols: list[str] = []
    outer_select_cols: list[str] = []

    dims = intent.dimensions or []
    for dim in dims:
        if dim not in _VALID_DIMS:
            raise UnsupportedDimensions(
                f"customer_rating_distribution 不支持维度 {dim!r}，"
                f"valid_dimensions={sorted(_VALID_DIMS)}"
            )
        col = _DIM_MAP[dim]
        if col not in inner_group_cols:
            inner_group_cols.append(col)
            outer_select_cols.append(col)

    # 若没有指定维度，默认按 grade 分组
    if not inner_group_cols:
        inner_group_cols = ["grade"]
        outer_select_cols = ["grade"]

    # WHERE 子句
    where_clauses: list[str] = ["expire_date IS NULL"]

    # filter 支持 grade / product_type
    filters = intent.filters or {}
    for k, v in filters.items():
        if k not in ("grade", "product_type", "rating_grade"):
            raise UnsupportedDimensions(
                f"customer_rating_distribution 不支持 filter {k!r}"
            )
        col = _DIM_MAP.get(k, k)
        if not _SAFE_RE.fullmatch(v):
            raise UnsupportedDimensions(f"filter {k}={v!r} 含非法字符")
        where_clauses.append(f"{col} = '{v}'")

    # 时间过滤（rated_at）
    tr = intent.time_range or {}
    start = tr.get("start")
    end = tr.get("end")
    if start and end:
        if not all(_DATE_RE.fullmatch(x) for x in (start, end)):
            raise UnsupportedDimensions("time_range 必须是 YYYY-MM-DD")
        if start == end:
            where_clauses.append(f"rated_at = DATE '{start}'")
        else:
            where_clauses.append(f"rated_at BETWEEN DATE '{start}' AND DATE '{end}'")

    where_str = "\n    AND ".join(where_clauses)
    inner_group_str = ", ".join(inner_group_cols)
    outer_col_str = ", ".join(outer_select_cols)

    sql = (
        f"SELECT {outer_col_str}, cnt * 1.0 / SUM(cnt) OVER () AS customer_rating_distribution\n"
        f"FROM (\n"
        f"  SELECT {inner_group_str}, COUNT(*) AS cnt\n"
        f"  FROM dwd_customer_rating\n"
        f"  WHERE {where_str}\n"
        f"  GROUP BY {inner_group_str}\n"
        f") sub\n"
        f"ORDER BY {outer_col_str}"
    )
    return sql
