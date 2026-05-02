"""dwm view 一致性校验：行数等于原表 DISTINCT id 数 + 子集关系."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.build import build


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("dwm_consistency") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_dwm_disbursement_matches_dws_distinct_loans(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_disbursement").fetchone()[0]
    dws_n = con.execute(
        "SELECT COUNT(DISTINCT loan_id) FROM dws_loan_daily_snapshot"
    ).fetchone()[0]
    assert dwm_n == dws_n, f"dwm_disbursement={dwm_n}, dws DISTINCT loan_id={dws_n}"
    con.close()


def test_dwm_application_row_count_matches_apply(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_application").fetchone()[0]
    apply_n = con.execute("SELECT COUNT(*) FROM dwd_loan_apply").fetchone()[0]
    assert dwm_n == apply_n
    con.close()


def test_dwm_fpd_subset_relationship(db):
    """D30+ 笔数 ≤ D7+ 笔数 ≤ D1+ 笔数（首逾阈值越严格命中越少）."""
    con = duckdb.connect(str(db), read_only=True)
    n1, n7, n30 = con.execute("""
        SELECT
            COUNT(*) FILTER (WHERE first_fpd1_date IS NOT NULL),
            COUNT(*) FILTER (WHERE first_fpd7_date IS NOT NULL),
            COUNT(*) FILTER (WHERE first_fpd30_date IS NOT NULL)
        FROM dwm_fpd
    """).fetchone()
    assert n30 <= n7 <= n1, f"D30+={n30} D7+={n7} D1+={n1}"
    con.close()


def test_dwm_credit_line_matches_dwd(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_credit_line").fetchone()[0]
    dwd_n = con.execute("SELECT COUNT(*) FROM dwd_credit_grant").fetchone()[0]
    assert dwm_n == dwd_n
    con.close()


def test_dwm_repayment_matches_dwd(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_repayment").fetchone()[0]
    dwd_n = con.execute(
        "SELECT COUNT(*) FROM dwd_repayment_record r "
        "WHERE EXISTS (SELECT 1 FROM dwm_disbursement d WHERE d.loan_id=r.loan_id)"
    ).fetchone()[0]
    assert dwm_n == dwd_n
    con.close()
