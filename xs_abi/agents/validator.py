"""Validator agent — C 路径 SQL 沙箱校验.

5 项检查 + auto-LIMIT 注入：
1. sqlglot 解析必须恰好 1 条语句
2. 顶层必须是 SELECT
3. FROM/JOIN 表名 ⊂ 白名单
4. 禁外部访问函数（read_csv / read_parquet / httpfs / glob 等）
5. EXPLAIN dry-run 必须无错（read-only 连接）
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb
import sqlglot
from sqlglot import expressions as exp

_TABLE_WHITELIST = frozenset({
    # Phase 1-4b 既有
    "dws_loan_daily_snapshot",
    "dwd_loan_apply",
    "dws_model_monitor_daily",
    "dwd_collection_case",
    # Phase 4c 扩入语义层
    "dim_customer",
    "dim_customer_tag",
    "dim_product",
    "dwd_repayment_record",
    "dwd_model_score",
    "dwd_strategy_decision",
    "dwd_feature_value",
    "dwd_collection_action",
})

_EXTERNAL_FN_RE = re.compile(
    r"\b(read_csv|read_parquet|read_json|read_csv_auto|"
    r"glob|httpfs|duckdb_extensions|pragma|copy)\s*\(",
    re.IGNORECASE,
)

_AUTO_LIMIT = 10000


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    sql: str
    error: str | None = None
    error_kind: Literal[
        "multi_statement", "non_select", "table_blacklist",
        "external_fn", "explain_fail",
    ] | None = None


def validate(sql: str, db_path: Path) -> ValidationResult:
    # 1. 单语句 + 顶层 SELECT
    try:
        parsed = sqlglot.parse(sql, dialect="duckdb")
    except sqlglot.errors.ParseError as e:
        return ValidationResult(False, sql, f"SQL parse error: {e}", "non_select")
    if len(parsed) != 1 or parsed[0] is None:
        return ValidationResult(False, sql, "must be exactly 1 statement", "multi_statement")
    stmt = parsed[0]
    if not isinstance(stmt, exp.Select):
        return ValidationResult(
            False, sql,
            f"top-level must be SELECT, got {type(stmt).__name__}",
            "non_select",
        )

    # 2. 表白名单（CTE 定义的别名不算"表"，从 used_tables 中排除）
    cte_names = {
        cte.alias_or_name
        for cte in stmt.find_all(exp.CTE)
        if cte.alias_or_name
    }
    used_tables = {t.name for t in stmt.find_all(exp.Table) if t.name}
    used_tables -= cte_names
    forbidden = used_tables - _TABLE_WHITELIST
    if forbidden:
        return ValidationResult(
            False, sql,
            f"tables not allowed: {sorted(forbidden)} (whitelist: {sorted(_TABLE_WHITELIST)})",
            "table_blacklist",
        )

    # 3. 禁外部访问函数（regex 比 AST 鲁棒：捕获嵌套 CTE 等情况）
    m = _EXTERNAL_FN_RE.search(sql)
    if m:
        return ValidationResult(
            False, sql, f"external function not allowed: {m.group(1)}",
            "external_fn",
        )

    # 4. Auto-LIMIT 注入（顶层缺则加，有则不动）
    if stmt.args.get("limit") is None:
        stmt.set("limit", exp.Limit(expression=exp.Literal.number(_AUTO_LIMIT)))
        sql = stmt.sql(dialect="duckdb")

    # 5. EXPLAIN dry-run（read-only；EXPLAIN 仅生成计划，不执行查询）
    try:
        with duckdb.connect(str(db_path), read_only=True) as con:
            con.execute(f"EXPLAIN {sql}")
    except Exception as e:  # noqa: BLE001
        return ValidationResult(
            False, sql, f"EXPLAIN failed: {e}", "explain_fail",
        )

    return ValidationResult(True, sql, None, None)
