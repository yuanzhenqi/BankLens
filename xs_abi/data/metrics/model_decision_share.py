"""各模型版本决策占比（per model_name）.

使用两层子查询 + window function 方式计算，避免 build_sql 的 GROUP BY / ORDER BY
与 SUM(COUNT(*)) OVER () 冲突。

内层：SELECT model_name, [model_version,] COUNT(*) AS cnt FROM dwd_model_score GROUP BY ...
外层：SELECT ..., cnt * 1.0 / SUM(cnt) OVER () AS model_decision_share
"""
from __future__ import annotations

import re

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import UnsupportedDimensions

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_RE = re.compile(r"^[A-Za-z0-9_\-\.]+$")

_VALID_DIMS = frozenset({"model_name", "model_version"})
_VALID_FILTER_KEYS = frozenset({"model_name", "model_version"})
_VALID_FILTER_VALUES: dict[str, frozenset[str]] = {
    "model_name": frozenset({"model_v1", "model_v2", "model_v3"}),
    "model_version": frozenset({"1.0", "2.0", "3.0"}),
}


def compose(intent: ParsedIntent) -> str:
    """手写两层 SQL，确保 window function 与 GROUP BY 兼容."""
    dims = intent.dimensions or []

    # 验证维度
    for dim in dims:
        if dim not in _VALID_DIMS:
            raise UnsupportedDimensions(
                f"model_decision_share 不支持维度 {dim!r}，"
                f"valid_dimensions={sorted(_VALID_DIMS)}"
            )

    # 默认按 model_name 分组
    inner_group_cols: list[str] = list(dict.fromkeys(
        (dims if dims else ["model_name"])
    ))
    outer_select_cols = inner_group_cols[:]

    # WHERE 子句
    where_clauses: list[str] = []

    # filter
    filters = intent.filters or {}
    for k, v in filters.items():
        if k not in _VALID_FILTER_KEYS:
            raise UnsupportedDimensions(
                f"model_decision_share 不支持 filter {k!r}"
            )
        allowed = _VALID_FILTER_VALUES.get(k)
        if allowed is not None and v not in allowed:
            raise UnsupportedDimensions(
                f"model_decision_share filter {k}={v!r} not in {sorted(allowed)}"
            )
        if not _SAFE_RE.fullmatch(v):
            raise UnsupportedDimensions(f"filter {k}={v!r} 含非法字符")
        where_clauses.append(f"{k} = '{v}'")

    # 时间过滤（score_date）
    tr = intent.time_range or {}
    start = tr.get("start")
    end = tr.get("end")
    if start and end:
        if not all(_DATE_RE.fullmatch(x) for x in (start, end)):
            raise UnsupportedDimensions("time_range 必须是 YYYY-MM-DD")
        if start == end:
            where_clauses.append(f"score_date = DATE '{start}'")
        else:
            where_clauses.append(f"score_date BETWEEN DATE '{start}' AND DATE '{end}'")

    inner_group_str = ", ".join(inner_group_cols)
    outer_col_str = ", ".join(outer_select_cols)
    where_str = ("\n  WHERE " + "\n    AND ".join(where_clauses)) if where_clauses else ""

    sql = (
        f"SELECT {outer_col_str}, cnt * 1.0 / SUM(cnt) OVER () AS model_decision_share\n"
        f"FROM (\n"
        f"  SELECT {inner_group_str}, COUNT(*) AS cnt\n"
        f"  FROM dwd_model_score{where_str}\n"
        f"  GROUP BY {inner_group_str}\n"
        f") sub\n"
        f"ORDER BY {outer_col_str}"
    )
    return sql
