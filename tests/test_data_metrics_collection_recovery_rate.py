"""collection_recovery_rate metric composer (特殊：dwd_collection_case)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.collection_recovery_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_stage_filter(db_path):
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"],
        filters={"enter_stage": "M3"},
    )
    sql = compose(intent)
    assert "FROM dwd_collection_case" in sql
    assert "enter_stage = 'M3'" in sql
    assert "exit_reason = 'recovered'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_stage(db_path):
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"],
        dimensions=["enter_stage"],
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1  # Phase 1 mock data only generates M1; real data has M1/M2/M3


def test_unsupported_dim_by_channel(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"], dimensions=["channel"],
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
