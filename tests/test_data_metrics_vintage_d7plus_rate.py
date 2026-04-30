"""vintage_d7plus_rate composer + 业务不变量 D7+ ≥ D30+."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d7plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_threshold_in_sql(db_path):
    """K=7 阈值出现在 CASE WHEN."""
    intent = ParsedIntent(metrics=["vintage_d7plus_rate"])
    sql = compose(intent)
    assert "max_dpd_in_mob >= 7" in sql


def test_basic_run(db_path):
    """实跑 DuckDB 全量 dpd_rate ∈ [0, 1]."""
    intent = ParsedIntent(metrics=["vintage_d7plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates)


def test_d7_geq_d30_invariant_no_segment(db_path):
    """业务不变量：同 cohort × MOB，D7+ rate ≥ D30+ rate（曾经 7+ ⊇ 曾经 30+）."""
    from xs_abi.data.metrics.vintage_d30plus_rate import compose as compose_d30
    sql_d7 = compose(ParsedIntent(metrics=["vintage_d7plus_rate"]))
    sql_d30 = compose_d30(ParsedIntent(metrics=["vintage_d30plus_rate"]))
    with duckdb.connect(str(db_path), read_only=True) as con:
        d7_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d7).fetchall()}
        d30_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d30).fetchall()}
    common = set(d7_rows) & set(d30_rows)
    assert len(common) > 0
    # 浮点容差 1e-6（防止 NULL/边界 cell）
    violations = [
        (k, d7_rows[k], d30_rows[k])
        for k in common
        if d7_rows[k] is not None and d30_rows[k] is not None
        and d7_rows[k] + 1e-6 < d30_rows[k]
    ]
    assert not violations, f"D7+ < D30+ at: {violations[:3]}"


def test_d7_geq_d30_invariant_channel_segment(db_path):
    """分 channel 同样满足 D7+ ≥ D30+ 不变量."""
    from xs_abi.data.metrics.vintage_d30plus_rate import compose as compose_d30
    sql_d7 = compose(ParsedIntent(
        metrics=["vintage_d7plus_rate"], dimensions=["channel"]
    ))
    sql_d30 = compose_d30(ParsedIntent(
        metrics=["vintage_d30plus_rate"], dimensions=["channel"]
    ))
    with duckdb.connect(str(db_path), read_only=True) as con:
        d7_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d7).fetchall()}
        d30_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d30).fetchall()}
    common = set(d7_rows) & set(d30_rows)
    violations = [
        k for k in common
        if d7_rows[k] is not None and d30_rows[k] is not None
        and d7_rows[k] + 1e-6 < d30_rows[k]
    ]
    assert not violations, f"D7+ < D30+ (channel): {violations[:3]}"
