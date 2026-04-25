"""Ground Truth Manifest 回归验证.

读 manifest YAML，对每个 known_value 重跑对应 SQL，断言 actual 在 expected ± tolerance 内.

SQL 模板与 Task 16 manifest.py 一一对应（DRY 缺陷：Phase 1 接受这种重复，
Phase 2 应抽到共享 SQL 层）.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import yaml


@dataclass
class VerifyResult:
    total: int = 0
    passed: int = 0
    failed: int = 0
    failures: list[str] = field(default_factory=list)


_METRIC_SQL = {
    "overdue_rate_m3": lambda f: f"""
        SELECT SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
               / NULLIF(SUM(principal_balance), 0)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = DATE '{f["stat_date"]}'
          AND loan_status IN ('NORMAL','OVERDUE')
          {(" AND product_type = '" + f["product_type"] + "'") if "product_type" in f else ""}
    """,
    "new_loan_amount": lambda f: f"""
        SELECT SUM(loan_amount)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = disbursement_date
          AND strftime(stat_date, '%Y-%m') = '{f["month"]}'
    """,
    "principal_balance": lambda f: f"""
        SELECT SUM(principal_balance)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = DATE '{f["stat_date"]}'
          AND loan_status IN ('NORMAL','OVERDUE')
    """,
    "approval_rate": lambda f: f"""
        SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0 /
               NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
        FROM dwd_loan_apply
        WHERE strftime(apply_date, '%Y-%m') = '{f["month"]}'
    """,
    "model_v2_ks": lambda f: f"""
        SELECT AVG(ks) FROM dws_model_monitor_daily
        WHERE model_name = 'model_v2' AND stat_date = DATE '{f["stat_date"]}'
    """,
    "collection_recovery_rate": lambda f: f"""
        SELECT AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)
        FROM dwd_collection_case
        WHERE enter_stage = '{f["enter_stage"]}'
    """,
}


def run_verification(db_path: Path, manifest_path: Path) -> VerifyResult:
    manifest = yaml.safe_load(Path(manifest_path).read_text())
    con = duckdb.connect(str(db_path), read_only=True)
    result = VerifyResult()
    try:
        for kv in manifest["known_values"]:
            metric = kv["metric"]
            result.total += 1
            if metric not in _METRIC_SQL:
                result.failed += 1
                result.failures.append(f"未知 metric: {metric}")
                continue
            sql = _METRIC_SQL[metric](kv["filters"])
            row = con.execute(sql).fetchone()
            actual = float(row[0]) if row and row[0] is not None else 0.0
            expected = float(kv["expected_value"])
            tol = float(kv["tolerance"])
            if abs(actual - expected) <= tol:
                result.passed += 1
            else:
                result.failed += 1
                result.failures.append(
                    f"{metric} {kv['filters']}: expected {expected}±{tol}, actual {actual}"
                )
    finally:
        con.close()
    return result
