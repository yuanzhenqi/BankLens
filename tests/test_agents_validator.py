"""Validator agent — sqlglot AST + DuckDB EXPLAIN 沙箱校验."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.agents.validator import ValidationResult, validate


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_simple_select_passes(db_path):
    sql = "SELECT 1 AS x"
    r = validate(sql, db_path)
    assert r.ok is True
    assert r.error is None
    assert r.error_kind is None


def test_drop_statement_rejected(db_path):
    r = validate("DROP TABLE dws_loan_daily_snapshot", db_path)
    assert r.ok is False
    assert r.error_kind == "non_select"


def test_multi_statement_rejected(db_path):
    r = validate("SELECT 1; SELECT 2", db_path)
    assert r.ok is False
    assert r.error_kind == "multi_statement"


def test_unparseable_sql_rejected(db_path):
    r = validate("THIS IS NOT SQL AT ALL", db_path)
    assert r.ok is False
    # parse error 归到 non_select（顶层非 SELECT）
    assert r.error_kind in ("non_select", "multi_statement")


def test_table_in_whitelist_passes(db_path):
    sql = "SELECT COUNT(*) FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is True


def test_table_not_in_whitelist_rejected(db_path):
    sql = "SELECT COUNT(*) FROM users_secret"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "table_blacklist"
    assert "users_secret" in r.error


def test_read_csv_rejected(db_path):
    sql = "SELECT * FROM read_csv('/tmp/leaked.csv')"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "external_fn"
    assert "read_csv" in r.error


def test_httpfs_rejected(db_path):
    sql = "SELECT * FROM httpfs('http://evil/x')"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "external_fn"


def test_auto_limit_injected_when_missing(db_path):
    sql = "SELECT COUNT(*) FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is True
    assert "LIMIT 10000" in r.sql.upper().replace(" ", " ")


def test_existing_limit_not_overridden(db_path):
    sql = "SELECT * FROM dws_loan_daily_snapshot LIMIT 50"
    r = validate(sql, db_path)
    assert r.ok is True
    # 用户显式给的赢；不应把 50 改成 10000
    assert "LIMIT 50" in r.sql or "limit 50" in r.sql.lower()
    assert "10000" not in r.sql


def test_explain_fails_on_unknown_column(db_path):
    sql = "SELECT nonexistent_column FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "explain_fail"


def test_phase4a_real_sql_passes(db_path):
    """Phase 4a 实际 builder 产出的 SQL 必须能过 Validator."""
    sql = (
        "SELECT strftime(stat_date, '%Y-%m') AS month, "
        "SUM(principal_balance) AS principal_balance "
        "FROM dws_loan_daily_snapshot "
        "WHERE loan_status IN ('NORMAL', 'OVERDUE') "
        "AND stat_date BETWEEN DATE '2025-04-01' AND DATE '2026-03-31' "
        "GROUP BY month ORDER BY month"
    )
    r = validate(sql, db_path)
    assert r.ok is True, f"Phase 4a SQL should pass: {r.error}"
