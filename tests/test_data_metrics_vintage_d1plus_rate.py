"""vintage_d1plus_rate composer + 业务不变量 D1+ ≥ D7+."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d1plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_threshold_is_1(db_path):
    intent = ParsedIntent(metrics=["vintage_d1plus_rate"])
    sql = compose(intent)
    assert "max_dpd_in_mob >= 1" in sql


def test_basic_run_d1(db_path):
    intent = ParsedIntent(metrics=["vintage_d1plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates)


def test_d1_geq_d7_invariant(db_path):
    """业务不变量：D1+ ≥ D7+（曾经 1+ ⊇ 曾经 7+）."""
    from xs_abi.data.metrics.vintage_d7plus_rate import compose as compose_d7
    sql_d1 = compose(ParsedIntent(metrics=["vintage_d1plus_rate"]))
    sql_d7 = compose_d7(ParsedIntent(metrics=["vintage_d7plus_rate"]))
    with duckdb.connect(str(db_path), read_only=True) as con:
        d1_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d1).fetchall()}
        d7_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d7).fetchall()}
    common = set(d1_rows) & set(d7_rows)
    assert len(common) > 0
    violations = [
        (k, d1_rows[k], d7_rows[k])
        for k in common
        if d1_rows[k] is not None and d7_rows[k] is not None
        and d1_rows[k] + 1e-6 < d7_rows[k]
    ]
    assert not violations, f"D1+ < D7+ at: {violations[:3]}"


def test_d1_geq_d30_invariant_via_transitivity(db_path):
    """传递不变量：D1+ ≥ D30+（含义 ⊇ 测试）."""
    from xs_abi.data.metrics.vintage_d30plus_rate import compose as compose_d30
    sql_d1 = compose(ParsedIntent(metrics=["vintage_d1plus_rate"]))
    sql_d30 = compose_d30(ParsedIntent(metrics=["vintage_d30plus_rate"]))
    with duckdb.connect(str(db_path), read_only=True) as con:
        d1_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d1).fetchall()}
        d30_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d30).fetchall()}
    common = set(d1_rows) & set(d30_rows)
    violations = [k for k in common
                  if d1_rows[k] is not None and d30_rows[k] is not None
                  and d1_rows[k] + 1e-6 < d30_rows[k]]
    assert not violations, f"D1+ < D30+: {violations[:3]}"
