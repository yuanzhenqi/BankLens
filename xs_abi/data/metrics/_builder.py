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
    """共享 SQL 拼装：处理 granularity + dimensions + filters + time_range.

    后续任务会逐步实现各分支。本任务先返回占位 SQL 让骨架测试通过.
    """
    return f"SELECT 1 AS {spec.name}"
