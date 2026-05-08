"""单条授信规则命中量：rule_hit 字符串中含某 rule_id 的笔数.

dwd_strategy_decision.rule_hit 是逗号分隔的 rule_id 列表（'CR_AGE_RANGE,CR_SCORE_THRESHOLD'）。
本 metric 通过 LIKE pattern 匹配命中。intent.filters 可含 rule_id。
不指定 rule_id 时退化为有 rule_hit 的总决策数。
"""
from __future__ import annotations

import re

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import UnsupportedDimensions

_RULE_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def compose(intent: ParsedIntent) -> str:
    """直接拼装 SQL，不经 build_sql（rule_id 需要 LIKE，不能用 = 等值）."""
    rule_id = intent.filters.get("rule_id") if intent.filters else None
    where_clauses: list[str] = ["rule_hit IS NOT NULL", "rule_hit <> ''"]

    if rule_id:
        if not _RULE_ID_RE.fullmatch(rule_id):
            raise UnsupportedDimensions(f"rule_id 含非法字符: {rule_id!r}")
        where_clauses.append(f"(',' || rule_hit || ',') LIKE '%,{rule_id},%'")

    # 时间过滤
    tr = intent.time_range or {}
    start = tr.get("start")
    end = tr.get("end")
    if start and end:
        if not all(_DATE_RE.fullmatch(x) for x in (start, end)):
            raise UnsupportedDimensions("time_range 必须是 YYYY-MM-DD")
        if start == end:
            where_clauses.append(f"decision_date = DATE '{start}'")
        else:
            where_clauses.append(f"decision_date BETWEEN DATE '{start}' AND DATE '{end}'")

    # granularity 时间分组
    selects: list[str] = []
    group_cols: list[str] = []
    if intent.granularity == "month":
        selects.append("strftime(decision_date, '%Y-%m') AS month")
        group_cols.append("month")
    elif intent.granularity == "quarter":
        selects.append(
            "strftime(decision_date, '%Y') || '-Q' || "
            "CAST(EXTRACT(QUARTER FROM decision_date) AS VARCHAR) AS quarter"
        )
        group_cols.append("quarter")

    selects.append("COUNT(*) AS credit_rule_hit_count")

    sql = (
        "SELECT " + ", ".join(selects)
        + "\nFROM dwd_strategy_decision"
        + "\nWHERE " + "\n  AND ".join(where_clauses)
    )
    if group_cols:
        sql += "\nGROUP BY " + ", ".join(group_cols)
        sql += "\nORDER BY " + ", ".join(group_cols)
    return sql
