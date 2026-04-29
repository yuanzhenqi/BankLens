"""collection_case_count composer (催收案件数)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.collection_case_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(metrics=["collection_case_count"])
    sql = compose(intent)
    assert "COUNT(*)" in sql
    assert "FROM dwd_collection_case" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_dim_by_stage(db_path):
    intent = ParsedIntent(
        metrics=["collection_case_count"],
        dimensions=["enter_stage"],
    )
    sql = compose(intent)
    assert "GROUP BY enter_stage" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1


def test_with_product_filter(db_path):
    intent = ParsedIntent(
        metrics=["collection_case_count"],
        filters={"product_type": "CL"},
    )
    sql = compose(intent)
    assert "product_type = 'CL'" in sql
