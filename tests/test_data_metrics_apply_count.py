"""apply_count composer (基础 COUNT)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.apply_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    # Phase 4f M3: apply_count migrated to dwm_application, COUNT(DISTINCT apply_id)
    intent = ParsedIntent(
        metrics=["apply_count"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "COUNT(DISTINCT apply_id)" in sql
    assert "FROM dwm_application" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_with_status_filter(db_path):
    intent = ParsedIntent(
        metrics=["apply_count"],
        filters={"apply_status": "APPROVED"},
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "apply_status = 'APPROVED'" in sql


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["apply_count"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY channel" in sql
