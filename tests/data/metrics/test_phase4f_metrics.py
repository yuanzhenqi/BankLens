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


@pytest.mark.parametrize("metric,col", [
    ("fpd_d1_count", "first_fpd1_date"),
    ("fpd_d7_count", "first_fpd7_date"),
    ("fpd_d30_count", "first_fpd30_date"),
])
def test_fpd_count_metrics(db, metric, col):
    intent = ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={})
    sql = COMPOSERS[metric](intent)
    assert col in sql
    assert "dwm_fpd" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_fpd_count_subset_relationship_via_composers(db):
    """各产品 D30+ ≤ D7+ ≤ D1+."""
    con = duckdb.connect(str(db), read_only=True)
    counts = {}
    for metric in ("fpd_d1_count", "fpd_d7_count", "fpd_d30_count"):
        sql = COMPOSERS[metric](ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={}))
        rows = con.execute(sql).fetchall()
        counts[metric] = {r[0]: r[1] for r in rows}
    for product in counts["fpd_d1_count"]:
        n1 = counts["fpd_d1_count"].get(product, 0)
        n7 = counts["fpd_d7_count"].get(product, 0)
        n30 = counts["fpd_d30_count"].get(product, 0)
        assert n30 <= n7 <= n1, f"{product} D30+={n30} D7+={n7} D1+={n1}"
    con.close()


@pytest.mark.parametrize("metric,col", [
    ("fpd_d1_rate", "first_fpd1_date"),
    ("fpd_d7_rate", "first_fpd7_date"),
    ("fpd_d30_rate", "first_fpd30_date"),
])
def test_fpd_rate_metrics_within_zero_one(db, metric, col):
    intent = ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={})
    sql = COMPOSERS[metric](intent)
    assert col in sql
    assert "dwm_fpd" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1, f"{metric} rate={r[-1]}"
    con.close()


def test_current_overdue_count_supports_stage(db):
    intent = ParsedIntent(metrics=["current_overdue_count"], dimensions=["overdue_stage_basic"], filters={})
    sql = COMPOSERS["current_overdue_count"](intent)
    assert "dwm_current_overdue" in sql
    assert "is_currently_overdue" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    stages = {r[0] for r in rows}
    assert stages <= {"M1", "M2", "M3", "M3+"}  # M0 被 is_currently_overdue 过滤
    con.close()


def test_overdue_balance(db):
    intent = ParsedIntent(metrics=["overdue_balance"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["overdue_balance"](intent)
    assert "SUM(overdue_balance)" in sql
    assert "dwm_current_overdue" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    for r in rows:
        if r[-1] is not None:
            assert float(r[-1]) >= 0
    con.close()


def test_credit_grant_amount(db):
    intent = ParsedIntent(metrics=["credit_grant_amount"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_grant_amount"](intent)
    assert "SUM(credit_limit)" in sql
    assert "dwm_credit_line" in sql
    assert "ACTIVE" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    for r in rows:
        assert float(r[-1]) > 0
    con.close()


def test_credit_grant_count(db):
    intent = ParsedIntent(metrics=["credit_grant_count"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_grant_count"](intent)
    assert "COUNT(*)" in sql
    assert "dwm_credit_line" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_credit_utilization_within_zero_one(db):
    intent = ParsedIntent(metrics=["credit_utilization"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_utilization"](intent)
    assert "SUM(used_amount)" in sql
    assert "SUM(credit_limit)" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1
    con.close()
