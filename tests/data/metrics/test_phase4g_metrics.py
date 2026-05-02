"""Phase 4g metric 单测."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.build import build
from xs_abi.data.metrics import COMPOSERS


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("phase4g_metrics") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_fraud_detection_count(db):
    intent = ParsedIntent(metrics=["fraud_detection_count"], dimensions=["fraud_type"], filters={})
    sql = COMPOSERS["fraud_detection_count"](intent)
    assert "dwd_fraud_detection" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    # 多种 fraud_type，加 NULL 一行（is_flagged=False）
    assert len(rows) >= 2
    con.close()


def test_fraud_block_rate(db):
    intent = ParsedIntent(metrics=["fraud_block_rate"])
    sql = COMPOSERS["fraud_block_rate"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert 0.02 <= float(val) <= 0.10
    con.close()


def test_fraud_score_avg_within_range(db):
    intent = ParsedIntent(metrics=["fraud_score_avg"])
    sql = COMPOSERS["fraud_score_avg"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert 0 <= float(val) <= 1
    con.close()


def test_reject_reason_count(db):
    intent = ParsedIntent(metrics=["reject_reason_count"], dimensions=["reason_code"], filters={})
    sql = COMPOSERS["reject_reason_count"](intent)
    assert "dwd_reject_reason" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 5  # at least 5 reasons
    con.close()
