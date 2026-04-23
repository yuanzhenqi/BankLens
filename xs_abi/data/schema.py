"""12 张表的 DuckDB DDL."""
from __future__ import annotations

import duckdb

ALL_TABLES: list[str] = [
    "dim_customer",
    "dim_customer_tag",
    "dim_product",
    "dwd_loan_apply",
    "dws_loan_daily_snapshot",
    "dwd_repayment_record",
    "dwd_model_score",
    "dwd_strategy_decision",
    "dwd_feature_value",
    "dwd_collection_case",
    "dwd_collection_action",
    "dws_model_monitor_daily",
]


_DDL = """
CREATE TABLE IF NOT EXISTS dim_customer (
    cust_id VARCHAR PRIMARY KEY,
    age INTEGER,
    gender VARCHAR,
    city VARCHAR,
    province VARCHAR,
    income_level VARCHAR,
    credit_score_bin INTEGER,
    register_date DATE
);

CREATE TABLE IF NOT EXISTS dim_customer_tag (
    cust_id VARCHAR,
    tag_group VARCHAR,
    tag_value VARCHAR,
    effective_date DATE,
    expire_date DATE
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_type VARCHAR PRIMARY KEY,
    product_name VARCHAR,
    product_category VARCHAR,
    term_months INTEGER,
    rate_range VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_loan_apply (
    apply_id VARCHAR PRIMARY KEY,
    cust_id VARCHAR,
    apply_date DATE,
    apply_amount DECIMAL(18,2),
    product_type VARCHAR,
    channel VARCHAR,
    apply_status VARCHAR
);

CREATE TABLE IF NOT EXISTS dws_loan_daily_snapshot (
    loan_id VARCHAR,
    cust_id VARCHAR,
    product_type VARCHAR,
    channel VARCHAR,
    region VARCHAR,
    loan_amount DECIMAL(18,2),
    principal_balance DECIMAL(18,2),
    overdue_days INTEGER,
    loan_status VARCHAR,
    stat_date DATE,
    disbursement_date DATE,
    apr DECIMAL(6,4),
    term_months INTEGER
);

CREATE TABLE IF NOT EXISTS dwd_repayment_record (
    loan_id VARCHAR,
    repayment_date DATE,
    amount DECIMAL(18,2),
    principal DECIMAL(18,2),
    interest DECIMAL(18,2),
    penalty DECIMAL(18,2),
    period_no INTEGER,
    repayment_type VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_model_score (
    apply_id VARCHAR,
    cust_id VARCHAR,
    model_name VARCHAR,
    model_version VARCHAR,
    score DOUBLE,
    score_bin INTEGER,
    score_date DATE
);

CREATE TABLE IF NOT EXISTS dwd_strategy_decision (
    apply_id VARCHAR,
    cust_id VARCHAR,
    strategy_name VARCHAR,
    strategy_version VARCHAR,
    rule_hit VARCHAR,
    decision VARCHAR,
    decision_date DATE
);

CREATE TABLE IF NOT EXISTS dwd_feature_value (
    cust_id VARCHAR,
    apply_date DATE,
    feature_name VARCHAR,
    feature_value DOUBLE,
    feature_value_str VARCHAR,
    feature_bin INTEGER,
    feature_version VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_collection_case (
    case_id VARCHAR PRIMARY KEY,
    loan_id VARCHAR,
    cust_id VARCHAR,
    enter_date DATE,
    enter_stage VARCHAR,
    enter_principal DECIMAL(18,2),
    exit_date DATE,
    exit_reason VARCHAR,
    recovered_amount DECIMAL(18,2)
);

CREATE TABLE IF NOT EXISTS dwd_collection_action (
    action_id VARCHAR PRIMARY KEY,
    case_id VARCHAR,
    action_date DATE,
    action_type VARCHAR,
    contact_result VARCHAR,
    promise_date DATE,
    promise_amount DECIMAL(18,2),
    collector_id VARCHAR
);

CREATE TABLE IF NOT EXISTS dws_model_monitor_daily (
    model_name VARCHAR,
    model_version VARCHAR,
    stat_date DATE,
    psi DOUBLE,
    ks DOUBLE,
    auc DOUBLE,
    sample_cnt INTEGER,
    reject_rate DOUBLE
);
"""


def create_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(_DDL)
