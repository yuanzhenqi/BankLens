"""model_v2_ks metric composer (无可拆维度)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_v2_ks import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_filtered_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dws_model_monitor_daily" in sql
    assert "model_name = 'model_v2'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_month_trend(db_path):
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        granularity="month",
        filters={"model_name": "model_v2"},
        time_range={"start": "2025-10-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1


def test_unsupported_dim_by_channel(db_path):
    """KS 不可拆 channel — valid_dimensions 为空."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(metrics=["model_v2_ks"], dimensions=["channel"])
    with pytest.raises(UnsupportedDimensions):
        compose(intent)


def test_default_model_name_when_filter_omitted(db_path):
    """manifest/verify 路径只传 stat_date，没 model_name → 默认 model_v2."""
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        time_range={"start": "2025-12-31", "end": "2025-12-31"},
    )
    sql = compose(intent)
    assert "model_name = 'model_v2'" in sql  # 默认填上
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    val = rows[0][0]
    assert val is not None
    # manifest 期望 0.382±0.02（v2 在 2025-12-31 的真实值）
    assert 0.36 <= val <= 0.40


def test_explicit_model_name_overrides_default(db_path):
    """用户显式传 model_name 覆盖默认."""
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        filters={"model_name": "model_v3"},
        time_range={"start": "2025-12-31", "end": "2025-12-31"},
    )
    sql = compose(intent)
    assert "model_name = 'model_v3'" in sql
    assert "model_name = 'model_v2'" not in sql
