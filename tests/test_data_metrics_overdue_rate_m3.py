"""overdue_rate_m3 metric composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.overdue_rate_m3 import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_filters(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "overdue_days >= 90" in sql
    assert "product_type = 'CL'" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_month_trend(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 12  # 12 个月
    months = [r[0] for r in rows]
    assert months == sorted(months)  # ORDER BY month


def test_dimension_split_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        dimensions=["channel"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 至少 2 个 channel


def test_two_dim_month_x_product(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        dimensions=["product_type"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 12  # 至少 12 月 × ≥1 产品
    assert len(rows[0]) == 3  # month, product_type, value
