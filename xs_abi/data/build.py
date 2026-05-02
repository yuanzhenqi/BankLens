"""造数编排入口：串联所有 generator，输出到 DuckDB 文件.

流程（顺序要求）：
  1. customers 维度
  2. tags 标签（依赖 customers）
  3. products 字典
  4. applies 申请（依赖 customers, temporal 规则）
  5. scores 打分（依赖 applies）
  6. decisions 决策（依赖 applies + scores）
  7. features 变量（依赖 applies + customers, drift 规则）
  8. loans + repayment 贷款生命周期（依赖 applies + scores + customers, hazard 规则）
  9. collections 催收（从 snapshot 抽 M1 入催事件）
  10. monitor 日报（独立，仅依赖 cfg）
  11. 授信表（依赖 customers + loans 派生 used_amount）
  12. 反欺诈识别（每笔 apply 都过）
  13. 拒绝原因（依赖 fraud 输出 + applies 状态）

RNG 消费顺序固定. 确定性：同一 seed + 同一 config 生成完全相同文件.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from xs_abi.data.config import load_config
from xs_abi.data.generators.applies import gen_applies
from xs_abi.data.generators.collections import gen_collections
from xs_abi.data.generators.credit_grant import gen_credit_grant
from xs_abi.data.generators.customer_rating import gen_customer_rating
from xs_abi.data.generators.customers import gen_customers
from xs_abi.data.generators.decisions import gen_decisions
from xs_abi.data.generators.features import gen_features
from xs_abi.data.generators.fraud_detection import gen_fraud_detection
from xs_abi.data.generators.loans import gen_loans
from xs_abi.data.generators.monitor import gen_monitor
from xs_abi.data.generators.products import gen_products
from xs_abi.data.generators.reject_reason import gen_reject_reason
from xs_abi.data.generators.scores import gen_scores
from xs_abi.data.generators.static_dictionaries import (
    get_credit_rules, get_drawdown_rules, get_feature_variables,
    get_fraud_types, get_models, get_rating_grades, get_reject_reasons,
)
from xs_abi.data.generators.tags import gen_customer_tags
from xs_abi.data.schema import create_schema
from xs_abi.data.views import create_dwm_views, load_registry


_OVERDUE_M1_DAYS = 30  # 首次入催时 overdue_days 的值


def build(config_path: Path, output_path: Path, seed: int | None = None) -> None:
    """原子化造数：写入 .tmp 文件成功后再 rename，失败时清理 tmp 不影响现有目标."""
    import os

    cfg = load_config(config_path)
    actual_seed = seed if seed is not None else cfg.seed
    rng = np.random.default_rng(actual_seed)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(output_path.name + ".tmp")
    # 清理上次失败留下的 tmp
    if tmp_path.exists():
        tmp_path.unlink()

    con = duckdb.connect(str(tmp_path))
    try:
        create_schema(con)

        # 1-3: 维度数据
        customers = gen_customers(cfg, rng)
        tags = gen_customer_tags(customers, cfg, rng)
        products = gen_products(cfg)

        # 4-7: 申请 + 模型 + 决策 + 变量
        applies = gen_applies(customers, cfg, rng)
        scores = gen_scores(applies, cfg, rng)  # 注意：cfg 签名（Task 12 fix）
        decisions = gen_decisions(applies, scores, rng)
        features = gen_features(applies, customers, cfg, rng)

        # 8: 贷款生命周期
        snapshot, repayment = gen_loans(applies, scores, customers, cfg, rng)

        # 9: 从 snapshot 抽取 M1 入催事件作为 collections 输入
        # Phase 1 简化：每笔 loan 只记录一次入催（drop_duplicates loan_id）——
        # 再次默认的 loan 不会生成第二个 collection case. enter_date 取月末
        # 快照日（非真实逾期日），KPI 若测"催收介入时效"需按月粒度理解.
        coll_input = (
            snapshot[snapshot["overdue_days"] == _OVERDUE_M1_DAYS]
            .drop_duplicates(subset=["loan_id"])
            .rename(columns={
                "stat_date": "enter_date",
                "principal_balance": "enter_principal",
            })
            .assign(enter_stage="M1")
            [["loan_id", "cust_id", "enter_date", "enter_stage", "enter_principal"]]
            .reset_index(drop=True)
        )
        cases, actions = gen_collections(coll_input, cfg, rng)

        # 10: 模型监控（独立于 scores 数据，仅用 cfg 注入 KS 衰减）
        monitor = gen_monitor(scores, cfg, rng)

        # 11: 授信表（依赖 customers + loans 派生 used_amount）
        credit_grants = gen_credit_grant(customers, snapshot, cfg.credit_grant, rng)

        # 12: 反欺诈识别（每笔 apply 都过）
        fraud_detect = gen_fraud_detection(applies, rng)

        # 13: 拒绝原因（依赖 fraud 输出 + applies 状态）
        reject_reasons = gen_reject_reason(applies, fraud_detect, rng)

        # 14: 客户评级（依赖 applies + scores + snapshot 取首贷）
        customer_ratings = gen_customer_rating(applies, scores, snapshot, rng)

        # 写入 DuckDB（按 DDL 顺序）
        _insert(con, "dim_customer", customers)
        _insert(con, "dim_customer_tag", tags)
        _insert(con, "dim_product", products)
        _insert(con, "dwd_loan_apply", applies)
        _insert(con, "dws_loan_daily_snapshot", snapshot)
        _insert(con, "dwd_repayment_record", repayment)
        _insert(con, "dwd_model_score", scores)
        _insert(con, "dwd_strategy_decision", decisions)
        _insert(con, "dwd_feature_value", features)
        _insert(con, "dwd_collection_case", cases)
        _insert(con, "dwd_collection_action", actions)
        _insert(con, "dws_model_monitor_daily", monitor)
        _insert(con, "dwd_credit_grant", credit_grants)
        _insert(con, "dim_fraud_type", get_fraud_types())
        _insert(con, "dwd_fraud_detection", fraud_detect)
        _insert(con, "dim_reject_reason", get_reject_reasons())
        _insert(con, "dwd_reject_reason", reject_reasons)
        _insert(con, "dim_credit_rule", get_credit_rules())
        _insert(con, "dim_rating_grade", get_rating_grades())
        _insert(con, "dwd_customer_rating", customer_ratings)
        _insert(con, "dim_drawdown_rule", get_drawdown_rules())
        _insert(con, "dim_feature_variable", get_feature_variables())
        _insert(con, "dim_model", get_models())

        # dwm 宽表层（按 _registry.yml 顺序 CREATE OR REPLACE VIEW）
        registry = load_registry(Path("semantic/views/_registry.yml"))
        create_dwm_views(con, registry, Path("semantic/views"))

    except Exception:
        con.close()
        tmp_path.unlink(missing_ok=True)
        raise

    con.close()
    # 原子 rename（POSIX 保证原子性）
    os.replace(tmp_path, output_path)


def _insert(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame) -> None:
    """注册 DataFrame 为临时视图，INSERT 到目标表（列按位置对齐）."""
    if df.empty:
        return
    con.register("_tmp", df)
    try:
        con.execute(f"INSERT INTO {table} SELECT * FROM _tmp")
    finally:
        con.unregister("_tmp")
