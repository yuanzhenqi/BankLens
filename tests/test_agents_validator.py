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
