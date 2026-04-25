"""共享 metric SQL 模板.

manifest.py 用这些模板从 DuckDB 提取 expected_value，
verify.py 用同样模板重跑得到 actual，二者必然一致.
此前两个文件分别维护各自一份模板，approval_rate 修复时不得不改两遍——
是真实可量化的 DRY 债务.

每个 metric 的 lambda 接受 filters dict，返回 SQL 字符串.
"""
from __future__ import annotations

from typing import Callable


METRIC_SQL: dict[str, Callable[[dict], str]] = {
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
