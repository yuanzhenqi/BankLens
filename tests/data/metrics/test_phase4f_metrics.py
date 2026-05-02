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


def test_apply_count_uses_dwm_application_supports_region(db):
    intent = ParsedIntent(metrics=["apply_count"], dimensions=["region"], filters={})
    sql = COMPOSERS["apply_count"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_approval_rate_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["approval_rate"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["approval_rate"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_reject_rate_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["reject_rate"], dimensions=["channel"], filters={})
    sql = COMPOSERS["reject_rate"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_strategy_hit_rate_a_path_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["strategy_hit_rate"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["strategy_hit_rate"](intent)
    assert "dwm_application" in sql
    assert "strategy_decision" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    # ratio ∈ [0, 1]
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1
    con.close()


def test_disbursement_customer_count(db):
    intent = ParsedIntent(metrics=["disbursement_customer_count"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["disbursement_customer_count"](intent)
    assert "COUNT(DISTINCT cust_id)" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_first_disbursement_customer_count_filters_first_loan(db):
    intent = ParsedIntent(metrics=["first_disbursement_customer_count"], dimensions=["channel"], filters={})
    sql = COMPOSERS["first_disbursement_customer_count"](intent)
    assert "is_first_loan" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    sql_total = COMPOSERS["disbursement_customer_count"](
        ParsedIntent(metrics=["disbursement_customer_count"], dimensions=["channel"], filters={})
    )
    total_rows = {r[0]: r[1] for r in con.execute(sql_total).fetchall()}
    first_rows = {r[0]: r[1] for r in rows}
    for ch, n in first_rows.items():
        assert n <= total_rows[ch]
    con.close()
