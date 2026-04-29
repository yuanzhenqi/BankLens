"""model_ks composer (改造自 model_v2_ks，model_name 解耦为 dim)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_ks import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_explicit_model(db_path):
    intent = ParsedIntent(
        metrics=["model_ks"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "AVG(ks)" in sql
    assert "model_name = 'model_v2'" in sql
    assert "FROM dws_model_monitor_daily" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] is not None


def test_dim_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_ks"],
        dimensions=["model_name"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY model_name" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    # 至少 1 个模型有数据
    assert len(rows) >= 1


def test_no_default_model_no_filter(db_path):
    """改造点：不指定 model_name 时不再硬编 model_v2."""
    intent = ParsedIntent(
        metrics=["model_ks"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    where_clause = sql.split("WHERE", 1)[1] if "WHERE" in sql else ""
    assert "model_name" not in where_clause


def test_v2_alias_dispatches_to_model_ks():
    """COMPOSERS dict 应该有 model_v2_ks 别名指向 model_ks composer（向后兼容缓冲）."""
    from xs_abi.data.metrics import COMPOSERS
    assert "model_ks" in COMPOSERS
    assert "model_v2_ks" in COMPOSERS
    assert COMPOSERS["model_v2_ks"] is COMPOSERS["model_ks"]
