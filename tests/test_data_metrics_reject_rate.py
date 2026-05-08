"""reject_rate composer (Phase 4f: dwm_application 宽表)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.reject_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    # Phase 4f M3: reject_rate migrated to dwm_application
    intent = ParsedIntent(
        metrics=["reject_rate"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dwm_application" in sql
    assert "REJECTED" in sql
    assert "PENDING" in sql
    assert "apply_date" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["reject_rate"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY channel" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1
