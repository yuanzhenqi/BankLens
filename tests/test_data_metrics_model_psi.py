"""model_psi composer (模型 PSI)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_psi import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["model_psi"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "AVG(psi)" in sql
    assert "FROM dws_model_monitor_daily" in sql
    assert "model_name = 'model_v2'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_psi"],
        dimensions=["model_name"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY model_name" in sql
