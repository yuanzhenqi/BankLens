"""overdue_rate_m1 composer (≥30 天逾期率)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.overdue_rate_m1 import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_total(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "overdue_days >= 30" in sql
    assert "FROM dws_loan_daily_snapshot" in sql
    assert "loan_status IN ('NORMAL', 'OVERDUE')" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_with_product_filter(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "product_type = 'CL'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_product(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY product_type" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_unsupported_dim_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        dimensions=["age_bin"],
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
