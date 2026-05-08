"""dwm view loader 单测."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.build import build
from xs_abi.data.views import create_dwm_views, load_registry, ViewMeta


def test_load_registry_returns_list_of_view_meta():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    assert len(reg) >= 1
    assert all(isinstance(v, ViewMeta) for v in reg)
    names = {v.name for v in reg}
    assert "dwm_disbursement" in names


def test_view_meta_fields():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    by_name = {v.name: v for v in reg}
    d = by_name["dwm_disbursement"]
    assert d.source == "dwm_disbursement.sql"
    assert "dws_loan_daily_snapshot" in d.base_tables
    assert {f.name for f in d.fields} >= {"loan_id", "cust_id", "disbursement_amount"}


def _seed_db(tmp_path):
    out = tmp_path / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_dwm_disbursement_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, [r for r in reg if r.name == "dwm_disbursement"],
                    Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_disbursement").fetchone()[0]
    assert n > 1000, f"dwm_disbursement 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_disbursement").fetchall()}
    assert {"loan_id", "cust_id", "disbursement_amount", "product_type",
            "channel", "region", "is_first_loan", "disbursement_month"} <= cols
    con.close()


def test_dwm_application_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_application").fetchone()[0]
    assert n > 10_000, f"dwm_application 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_application").fetchall()}
    assert {"apply_id", "cust_id", "apply_date", "apply_status",
            "strategy_decision", "latest_score", "score_bin",
            "product_type", "channel", "is_first_apply"} <= cols
    con.close()


def test_dwm_repayment_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_repayment").fetchone()[0]
    assert n > 50_000, f"dwm_repayment 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_repayment").fetchall()}
    assert {"loan_id", "cust_id", "repay_date", "repay_amount",
            "disbursement_date", "mob", "product_type", "channel"} <= cols
    con.close()


def test_dwm_fpd_creatable_with_three_thresholds(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_fpd").fetchone()[0]
    assert n > 1000, f"dwm_fpd 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_fpd").fetchall()}
    assert {"loan_id", "cust_id", "first_fpd1_date",
            "first_fpd7_date", "first_fpd30_date",
            "mob_at_fpd1", "mob_at_fpd7", "mob_at_fpd30",
            "product_type", "channel"} <= cols
    # 子集关系：D30+ ≤ D7+ ≤ D1+
    n1 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd1_date IS NOT NULL").fetchone()[0]
    n7 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd7_date IS NOT NULL").fetchone()[0]
    n30 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd30_date IS NOT NULL").fetchone()[0]
    assert n30 <= n7 <= n1, f"D30+={n30} D7+={n7} D1+={n1}"
    con.close()


def test_dwm_current_overdue_creatable_with_dual_stage(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_current_overdue").fetchone()[0]
    assert n > 1000, f"dwm_current_overdue 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_current_overdue").fetchall()}
    assert {"loan_id", "cust_id", "is_currently_overdue", "overdue_days",
            "overdue_balance", "overdue_stage_basic", "overdue_stage_fine"} <= cols
    # basic stage 取值 5 段
    basic = {r[0] for r in con.execute(
        "SELECT DISTINCT overdue_stage_basic FROM dwm_current_overdue"
    ).fetchall()}
    assert basic <= {"M0", "M1", "M2", "M3", "M3+"}
    # fine stage 取值 7 段
    fine = {r[0] for r in con.execute(
        "SELECT DISTINCT overdue_stage_fine FROM dwm_current_overdue"
    ).fetchall()}
    assert fine <= {"M0", "M1", "M2", "M3", "M4", "M5", "M6+"}
    con.close()


def test_dwm_credit_line_creatable_and_utilization(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_credit_line").fetchone()[0]
    assert n > 5000, f"dwm_credit_line 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_credit_line").fetchall()}
    assert {"grant_id", "cust_id", "product_type", "credit_limit",
            "used_amount", "available_amount", "utilization_rate",
            "status", "grant_month"} <= cols
    # utilization_rate ∈ [0, 1]
    bad = con.execute(
        "SELECT COUNT(*) FROM dwm_credit_line "
        "WHERE utilization_rate < 0 OR utilization_rate > 1"
    ).fetchone()[0]
    assert bad == 0, f"utilization_rate 越界 {bad} 行"
    con.close()
