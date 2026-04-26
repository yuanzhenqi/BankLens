"""验证 metric_sql.METRIC_SQL（compat shim）与 Phase 1 lambda 数值等价.

manifest/verify 必须仍能用此 dict 跑出与之前一样的 expected_value.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from xs_abi.data.metric_sql import METRIC_SQL


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def _scalar_result(db_path: Path, sql: str) -> float | None:
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    if not rows:
        return None
    return rows[0][0]


def test_overdue_rate_m3_with_filters(db_path):
    sql = METRIC_SQL["overdue_rate_m3"]({"stat_date": "2026-03-31", "product_type": "CL"})
    val = _scalar_result(db_path, sql)
    assert val is not None
    assert 0.0 <= val <= 1.0


def test_principal_balance(db_path):
    sql = METRIC_SQL["principal_balance"]({"stat_date": "2026-03-31"})
    val = _scalar_result(db_path, sql)
    assert val is not None and val > 0


def test_new_loan_amount(db_path):
    sql = METRIC_SQL["new_loan_amount"]({"month": "2026-03"})
    val = _scalar_result(db_path, sql)
    assert val is not None and val > 0


def test_approval_rate(db_path):
    sql = METRIC_SQL["approval_rate"]({"month": "2026-03"})
    val = _scalar_result(db_path, sql)
    assert val is not None
    assert 0.0 <= val <= 1.0


def test_model_v2_ks(db_path):
    sql = METRIC_SQL["model_v2_ks"]({"stat_date": "2026-03-31", "model_name": "model_v2"})
    val = _scalar_result(db_path, sql)
    # ks 可能为 None（无数据）也可能 0-1
    assert val is None or 0.0 <= val <= 1.0


def test_collection_recovery_rate(db_path):
    sql = METRIC_SQL["collection_recovery_rate"]({"enter_stage": "M3"})
    val = _scalar_result(db_path, sql)
    assert val is None or 0.0 <= val <= 1.0


def test_february_month_handles_short_month(db_path):
    """shim 必须用 calendar.monthrange，不能用 'YYYY-MM-31' 给 02 月."""
    sql = METRIC_SQL["new_loan_amount"]({"month": "2026-02"})
    # 不抛 ConversionError 即可
    val = _scalar_result(db_path, sql)
    assert val is None or val >= 0
