"""approval_rate metric composer (特殊：dwd_loan_apply 表)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.approval_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_for_month(db_path):
    intent = ParsedIntent(
        metrics=["approval_rate"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dwd_loan_apply" in sql
    assert "apply_status='APPROVED'" in sql
    assert "apply_status != 'PENDING'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["approval_rate"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_region_unsupported_for_apply_table(db_path):
    """dwd_loan_apply 没 region 列 — region 在 valid_dimensions 之外."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["approval_rate"],
        dimensions=["region"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    with pytest.raises(UnsupportedDimensions) as exc:
        compose(intent)
    assert "region" in str(exc.value)
