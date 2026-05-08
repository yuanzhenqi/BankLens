"""23 张表的 DuckDB DDL."""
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
    "dwd_credit_grant",
    "dim_fraud_type",
    "dwd_fraud_detection",
    "dim_reject_reason",
    "dwd_reject_reason",
    "dim_credit_rule",
    "dim_rating_grade",
    "dwd_customer_rating",
    "dim_drawdown_rule",
    "dim_feature_variable",
    "dim_model",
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
    cust_id VARCHAR NOT NULL,
    tag_group VARCHAR NOT NULL,
    tag_value VARCHAR NOT NULL,
    effective_date DATE NOT NULL,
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
    cust_id VARCHAR NOT NULL,
    apply_date DATE NOT NULL,
    apply_amount DECIMAL(18,2),
    product_type VARCHAR NOT NULL,
    channel VARCHAR NOT NULL,
    apply_status VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dws_loan_daily_snapshot (
    loan_id VARCHAR NOT NULL,
    cust_id VARCHAR NOT NULL,
    product_type VARCHAR NOT NULL,
    channel VARCHAR NOT NULL,
    region VARCHAR,
    loan_amount DECIMAL(18,2),
    principal_balance DECIMAL(18,2),
    overdue_days INTEGER,
    loan_status VARCHAR NOT NULL,
    stat_date DATE NOT NULL,
    disbursement_date DATE NOT NULL,
    apr DECIMAL(6,4),
    term_months INTEGER
);

CREATE TABLE IF NOT EXISTS dwd_repayment_record (
    loan_id VARCHAR NOT NULL,
    repayment_date DATE NOT NULL,
    amount DECIMAL(18,2),
    principal DECIMAL(18,2),
    interest DECIMAL(18,2),
    penalty DECIMAL(18,2),
    period_no INTEGER NOT NULL,
    repayment_type VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_model_score (
    apply_id VARCHAR NOT NULL,
    cust_id VARCHAR NOT NULL,
    model_name VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    score DOUBLE,
    score_bin INTEGER,
    score_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dwd_strategy_decision (
    apply_id VARCHAR NOT NULL,
    cust_id VARCHAR NOT NULL,
    strategy_name VARCHAR NOT NULL,
    strategy_version VARCHAR,
    rule_hit VARCHAR,
    decision VARCHAR NOT NULL,
    decision_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dwd_feature_value (
    cust_id VARCHAR NOT NULL,
    apply_date DATE NOT NULL,
    feature_name VARCHAR NOT NULL,
    feature_value DOUBLE,
    feature_value_str VARCHAR,
    feature_bin INTEGER,
    feature_version VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_collection_case (
    case_id VARCHAR PRIMARY KEY,
    loan_id VARCHAR NOT NULL,
    cust_id VARCHAR NOT NULL,
    enter_date DATE NOT NULL,
    enter_stage VARCHAR NOT NULL,
    enter_principal DECIMAL(18,2),
    exit_date DATE,
    exit_reason VARCHAR,
    recovered_amount DECIMAL(18,2)
);

CREATE TABLE IF NOT EXISTS dwd_collection_action (
    action_id VARCHAR PRIMARY KEY,
    case_id VARCHAR NOT NULL,
    action_date DATE NOT NULL,
    action_type VARCHAR NOT NULL,
    contact_result VARCHAR,
    promise_date DATE,
    promise_amount DECIMAL(18,2),
    collector_id VARCHAR
);

CREATE TABLE IF NOT EXISTS dws_model_monitor_daily (
    model_name VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    stat_date DATE NOT NULL,
    psi DOUBLE,
    ks DOUBLE,
    auc DOUBLE,
    sample_cnt INTEGER,
    reject_rate DOUBLE
);

CREATE TABLE IF NOT EXISTS dwd_credit_grant (
    grant_id      VARCHAR PRIMARY KEY,
    cust_id       VARCHAR NOT NULL,
    product_type  VARCHAR NOT NULL,
    credit_limit  DECIMAL(18,2) NOT NULL,
    used_amount   DECIMAL(18,2) DEFAULT 0,
    grant_date    DATE NOT NULL,
    expire_date   DATE,
    status        VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_fraud_type (
    fraud_type   VARCHAR PRIMARY KEY,
    fraud_desc   VARCHAR NOT NULL,
    category     VARCHAR NOT NULL,
    severity     VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dwd_fraud_detection (
    apply_id        VARCHAR PRIMARY KEY,
    fraud_score     DECIMAL(6,4) NOT NULL,
    fraud_type      VARCHAR,
    is_flagged      BOOLEAN NOT NULL,
    detection_date  DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_reject_reason (
    reason_code   VARCHAR PRIMARY KEY,
    reason_desc   VARCHAR NOT NULL,
    category      VARCHAR NOT NULL,
    severity      VARCHAR NOT NULL,
    effective_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dwd_reject_reason (
    apply_id      VARCHAR PRIMARY KEY,
    reason_code   VARCHAR NOT NULL,
    sub_reason    VARCHAR,
    reject_date   DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_credit_rule (
    rule_id            VARCHAR PRIMARY KEY,
    rule_name          VARCHAR NOT NULL,
    rule_logic         VARCHAR,
    threshold          VARCHAR,
    applies_to_product VARCHAR NOT NULL,
    category           VARCHAR NOT NULL,
    severity           VARCHAR NOT NULL,
    owner              VARCHAR NOT NULL,
    version            VARCHAR NOT NULL,
    effective_date     DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_rating_grade (
    product_type     VARCHAR NOT NULL,
    grade            VARCHAR NOT NULL,
    score_min        INTEGER NOT NULL,
    score_max        INTEGER NOT NULL,
    limit_multiplier DECIMAL(4,2) NOT NULL,
    apr_discount     DECIMAL(6,4) NOT NULL,
    description      VARCHAR,
    PRIMARY KEY (product_type, grade)
);

CREATE TABLE IF NOT EXISTS dwd_customer_rating (
    rating_id       VARCHAR PRIMARY KEY,
    cust_id         VARCHAR NOT NULL,
    product_type    VARCHAR NOT NULL,
    grade           VARCHAR NOT NULL,
    score           INTEGER,
    model_name      VARCHAR NOT NULL,
    model_version   VARCHAR NOT NULL,
    rated_at        DATE NOT NULL,
    effective_date  DATE NOT NULL,
    expire_date     DATE
);

CREATE TABLE IF NOT EXISTS dim_drawdown_rule (
    rule_id            VARCHAR PRIMARY KEY,
    rule_name          VARCHAR NOT NULL,
    rule_logic         VARCHAR,
    threshold_default  DECIMAL(18,2),
    applies_to_product VARCHAR NOT NULL,
    category           VARCHAR NOT NULL,
    severity           VARCHAR NOT NULL,
    owner              VARCHAR NOT NULL,
    version            VARCHAR NOT NULL,
    effective_date     DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_feature_variable (
    feature_name    VARCHAR PRIMARY KEY,
    feature_label   VARCHAR NOT NULL,
    data_source     VARCHAR NOT NULL,
    data_type       VARCHAR NOT NULL,
    unit            VARCHAR,
    owner           VARCHAR NOT NULL,
    certified       BOOLEAN NOT NULL,
    description     VARCHAR,
    version         VARCHAR NOT NULL,
    effective_date  DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_model (
    model_name      VARCHAR NOT NULL,
    model_version   VARCHAR NOT NULL,
    model_type      VARCHAR NOT NULL,
    deploy_date     DATE NOT NULL,
    deprecate_date  DATE,
    status          VARCHAR NOT NULL,
    owner           VARCHAR NOT NULL,
    description     VARCHAR,
    PRIMARY KEY (model_name, model_version)
);
"""


def create_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(_DDL)
