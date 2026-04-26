"""共享 SQL builder：MetricSpec 数据类 + build_sql 函数 + UnsupportedDimensions 异常."""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.agents.state import ParsedIntent


class UnsupportedDimensions(Exception):
    """metric 不支持 intent 要求的维度组合 — orchestrator 捕获后降级 C 路径."""


@dataclass(frozen=True)
class MetricSpec:
    """一个 metric 的声明式描述：表名 + 聚合表达式 + 维度白名单."""
    name: str
    table: str
    agg_expr: str
    default_where: tuple[str, ...] = ()
    time_col: str = "stat_date"
    valid_filter_keys: tuple[str, ...] = ()
    valid_dimensions: tuple[str, ...] = ()


def build_sql(spec: MetricSpec, intent: ParsedIntent) -> str:
    """共享 SQL 拼装：处理 granularity + dimensions + filters + time_range."""
    selects: list[str] = []
    group_cols: list[str] = []

    # 1. granularity 时间维度
    if intent.granularity == "month":
        selects.append(f"strftime({spec.time_col}, '%Y-%m') AS month")
        group_cols.append("month")
    elif intent.granularity == "quarter":
        selects.append(
            f"strftime({spec.time_col}, '%Y') || '-Q' || "
            f"CAST(EXTRACT(QUARTER FROM {spec.time_col}) AS VARCHAR) AS quarter"
        )
        group_cols.append("quarter")

    # 2. 分类维度 (filter 赢，dim 同列时跳过；时间列已由 granularity 处理)
    used_filter_keys = set(intent.filters.keys())
    for dim in intent.dimensions:
        if dim == spec.time_col or dim == "stat_date":
            continue
        if dim in used_filter_keys:
            continue
        if dim not in spec.valid_dimensions:
            raise UnsupportedDimensions(
                f"{spec.name} 不支持按 {dim} 拆分（valid_dimensions={spec.valid_dimensions}）"
            )
        selects.append(dim)
        group_cols.append(dim)

    # 3. 主聚合表达式
    selects.append(f"{spec.agg_expr} AS {spec.name}")

    # 4. WHERE 业务 filter（时间相关一律走 time_range / granularity，不在这里）
    wheres = list(spec.default_where)
    for k, v in intent.filters.items():
        if k not in spec.valid_filter_keys:
            raise UnsupportedDimensions(
                f"{spec.name} 不支持过滤 {k}（valid_filter_keys={spec.valid_filter_keys}）"
            )
        wheres.append(f"{k} = '{v}'")

    # 5. 时间区间
    if intent.time_range:
        start = intent.time_range.get("start")
        end = intent.time_range.get("end")
        if start and end:
            if start == end:
                wheres.append(f"{spec.time_col} = DATE '{start}'")
            else:
                wheres.append(
                    f"{spec.time_col} BETWEEN DATE '{start}' AND DATE '{end}'"
                )

    # 6. 拼装
    sql = f"SELECT {', '.join(selects)}\nFROM {spec.table}"
    if wheres:
        sql += "\nWHERE " + "\n  AND ".join(wheres)
    if group_cols:
        sql += f"\nGROUP BY {', '.join(group_cols)}"
        sql += f"\nORDER BY {', '.join(group_cols)}"
    return sql
