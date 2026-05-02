"""Phase 4f 新增/迁移 metric 单测：composer 出 SQL + DuckDB 跑得通."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.build import build
from xs_abi.data.metrics import COMPOSERS


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("phase4f_metrics") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_new_loan_amount_uses_dwm_disbursement_and_supports_channel(db):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        dimensions=["channel"],
        filters={},
    )
    sql = COMPOSERS["new_loan_amount"](intent)
    assert "dwm_disbursement" in sql, f"expected dwm_disbursement in: {sql}"
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # at least multiple channels
    con.close()


def test_avg_loan_amount_uses_dwm_disbursement(db):
    intent = ParsedIntent(metrics=["avg_loan_amount"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["avg_loan_amount"](intent)
    assert "AVG(disbursement_amount)" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 多产品类型
    con.close()
