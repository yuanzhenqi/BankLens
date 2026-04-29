"""customer_count composer (含派生 age_bin dim)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.customer_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_total(db_path):
    intent = ParsedIntent(metrics=["customer_count"])
    sql = compose(intent)
    assert "COUNT(DISTINCT cust_id)" in sql
    assert "FROM dim_customer" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] > 0


def test_dim_by_age_bin(db_path):
    """派生 dim age_bin 用 CASE WHEN 表达式拼 SQL."""
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["age_bin"],
    )
    sql = compose(intent)
    assert "CASE WHEN age < 25" in sql
    assert "AS age_bin" in sql
    assert "GROUP BY age_bin" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    # 4-5 个 age_bin 切片有客户
    assert len(rows) >= 2


def test_dim_by_gender(db_path):
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["gender"],
    )
    sql = compose(intent)
    assert "GROUP BY gender" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_with_income_filter(db_path):
    intent = ParsedIntent(
        metrics=["customer_count"],
        filters={"income_level": "high"},
    )
    sql = compose(intent)
    assert "income_level = 'high'" in sql
