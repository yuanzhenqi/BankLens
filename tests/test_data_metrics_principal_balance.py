"""principal_balance metric composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.principal_balance import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "SUM(principal_balance)" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] > 0


def test_dimension_by_product_type(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 多个 product
    assert all(r[1] > 0 for r in rows)


def test_quarter_trend(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        granularity="quarter",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "EXTRACT(QUARTER" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1  # 至少 1 个季度（季末当日快照）


def test_unsupported_filter_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(metrics=["principal_balance"], filters={"unknown": "x"})
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
