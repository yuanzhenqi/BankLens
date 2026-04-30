"""vintage_d30plus_rate composer (实跑 DuckDB)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d30plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_basic_no_segment(db_path):
    """无客群拆 → segment='all', cohort × MOB 网格, dpd_rate ∈ [0,1]."""
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0
    # 列顺序：cohort, mob, segment, dpd_rate, cohort_amount, cohort_count
    assert all(r[2] == "all" for r in rows)
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates)
    # MOB 在 [0, 24]
    assert all(0 <= r[1] <= 24 for r in rows)


def test_with_channel_segment(db_path):
    """按 channel 拆 → 多个 segment 值."""
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    segments = {r[2] for r in rows}
    # 至少 2 个 channel 值（造数侧 3 个：app/branch/third_party）
    assert len(segments) >= 2
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates)


def test_with_income_level_segment_via_join(db_path):
    """按 income_level 拆 → 走 dim_customer JOIN."""
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["income_level"],
    )
    sql = compose(intent)
    assert "dim_customer" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    segments = {r[2] for r in rows}
    # 至少包含 low / mid / high 之一
    assert any(s in {"low", "mid", "high"} for s in segments)
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates)


def test_unsupported_dim_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["age_bin"],  # 不在 vintage 客群白名单
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)


def test_cohort_amount_present_and_positive(db_path):
    """放款金额参考列：所有非空 cell 都 > 0."""
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    amounts = [r[4] for r in rows if r[4] is not None]
    assert len(amounts) > 0
    assert all(a > 0 for a in amounts)
