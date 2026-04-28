"""共享 SQL builder：MetricSpec 数据类 + build_sql 函数 + UnsupportedDimensions 异常."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from xs_abi.agents.state import ParsedIntent

# 未声明 valid_filter_values 时的兜底字符集：字母数字下划线短横；阻断 ' " ; -- 等注入字符
_SAFE_VALUE_RE = re.compile(r"^[A-Za-z0-9_\-\.]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class UnsupportedDimensions(Exception):
    """metric 不支持 intent 要求的维度组合 — orchestrator 捕获后降级 C 路径."""


@dataclass(frozen=True)
class MetricSpec:
    """一个 metric 的声明式描述：表名 + 聚合表达式 + 维度白名单 + 值白名单."""
    name: str
    table: str
    agg_expr: str
    default_where: tuple[str, ...] = ()
    time_col: str = "stat_date"
    valid_filter_keys: tuple[str, ...] = ()
    valid_dimensions: tuple[str, ...] = ()
    # filter key → 允许的字面值集合；未列入的 key 兜底走 _SAFE_VALUE_RE 字符集校验.
    valid_filter_values: Mapping[str, frozenset[str]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    # 派生 dim → SQL 表达式（如 age_bin → 'CASE WHEN age < 25 ...'）；未列入的 dim 用字段名.
    dim_expressions: Mapping[str, str] = field(
        default_factory=lambda: MappingProxyType({})
    )


def _validate_filter_value(spec: MetricSpec, key: str, value: str) -> None:
    """阻 SQL 注入：要么命中显式白名单，要么过 _SAFE_VALUE_RE 字符集兜底."""
    allowed = spec.valid_filter_values.get(key)
    if allowed is not None:
        if value not in allowed:
            raise UnsupportedDimensions(
                f"{spec.name} filter {key}={value!r} not in {sorted(allowed)}"
            )
        return
    if not _SAFE_VALUE_RE.fullmatch(value):
        raise UnsupportedDimensions(
            f"{spec.name} filter {key}={value!r} contains unsafe characters"
        )


def _validate_iso_date(field: str, value: str) -> None:
    if not _DATE_RE.fullmatch(value):
        raise UnsupportedDimensions(
            f"time_range.{field}={value!r} not ISO YYYY-MM-DD"
        )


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
        # 派生 dim：用 expression AS 别名；非派生 dim：直接用字段名
        expr = spec.dim_expressions.get(dim)
        if expr:
            selects.append(f"{expr} AS {dim}")
        else:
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
        _validate_filter_value(spec, k, v)
        wheres.append(f"{k} = '{v}'")

    # 5. 时间区间
    if intent.time_range:
        start = intent.time_range.get("start")
        end = intent.time_range.get("end")
        if start and end:
            _validate_iso_date("start", start)
            _validate_iso_date("end", end)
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
