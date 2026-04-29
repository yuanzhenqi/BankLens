"""new_customer_count composer (新客数, time_col=register_date)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.new_customer_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_time_range(db_path):
    intent = ParsedIntent(
        metrics=["new_customer_count"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "COUNT(*)" in sql
    assert "FROM dim_customer" in sql
    assert "register_date" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_dim_by_gender(db_path):
    intent = ParsedIntent(
        metrics=["new_customer_count"],
        dimensions=["gender"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY gender" in sql


def test_dim_by_age_bin_uses_expression(db_path):
    """派生 age_bin 应用 customer_count 同款 CASE WHEN."""
    intent = ParsedIntent(
        metrics=["new_customer_count"],
        dimensions=["age_bin"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "CASE WHEN age < 25" in sql
    assert "AS age_bin" in sql
