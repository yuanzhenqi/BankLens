"""new_loan_amount metric composer — Phase 4f 迁移后使用 dwm_disbursement."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.build import build
from xs_abi.data.metrics.new_loan_amount import compose


@pytest.fixture(scope="module")
def db_path(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("new_loan_amount") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_scalar_for_one_month(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "SUM(disbursement_amount)" in sql
    assert "dwm_disbursement" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] > 0


def test_three_month_trend(db_path):
    """这就是用户问的 '近 3 个月放款情况'."""
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        granularity="month",
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "strftime(disbursement_date, '%Y-%m') AS month" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 3  # 3 个月
    assert all(r[1] > 0 for r in rows)


def test_dim_by_product(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_two_dim_month_x_channel(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        granularity="month",
        dimensions=["channel"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 3
    assert len(rows[0]) == 3
