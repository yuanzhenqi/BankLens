"""SQL Composer — A 模板路径（dispatch 到 per-metric composers）+ C 自由生成路径（LLM）."""
from __future__ import annotations

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.data.metrics import COMPOSERS
from xs_abi.llm.base import LLMClient


def compose_a(intent: ParsedIntent, linked: list[LinkedMetric]) -> tuple[str, str]:
    """A 路径 — dispatch 到 xs_abi.data.metrics.<name>.compose(intent).

    返回 (sql, rationale).

    抛 KeyError：metric 不在治理库.
    抛 UnsupportedDimensions：维度组合超出 metric 白名单 → 调用方应捕获并降级 C 路径.
    """
    if not linked:
        raise ValueError("compose_a requires at least one LinkedMetric")
    metric_name = linked[0].name
    composer = COMPOSERS[metric_name]  # KeyError if unknown
    sql = composer(intent)
    return sql, f"A 路径 · 模板 {metric_name}"


# ===== Path C =====

class _ComposerCResponse(BaseModel):
    sql: str
    rationale: str


_SCHEMA_DDL = """
-- 贷款日快照（最常用）
CREATE TABLE dws_loan_daily_snapshot (
    loan_id STRING, cust_id STRING, product_type STRING,
    channel STRING, region STRING,
    loan_amount DECIMAL(18,2), principal_balance DECIMAL(18,2),
    overdue_days INT, loan_status STRING,
    stat_date DATE, disbursement_date DATE,
    apr DECIMAL(6,4), term_months INT
);

-- 申请流水
CREATE TABLE dwd_loan_apply (
    apply_id STRING, cust_id STRING, apply_date DATE,
    apply_amount DECIMAL(18,2), product_type STRING,
    channel STRING, apply_status STRING  -- 'APPROVED'/'REJECTED'/'PENDING'
);

-- 模型监控（KS、AUC 等）
CREATE TABLE dws_model_monitor_daily (
    model_name STRING, stat_date DATE, ks DOUBLE, auc DOUBLE
);

-- 催收单
CREATE TABLE dwd_collection_case (
    case_id STRING, loan_id STRING, enter_stage STRING,
    exit_reason STRING, enter_date DATE, exit_date DATE
);
""".strip()


_FEW_SHOT = """
示例 1：
Q: 上个月信用卡放款金额
SQL: SELECT SUM(loan_amount) FROM dws_loan_daily_snapshot
     WHERE stat_date = disbursement_date
       AND product_type = 'CC'
       AND strftime(stat_date, '%Y-%m') = '2026-03';
Rationale: 信用卡 product_type=CC，放款日 = 快照日。

示例 2：
Q: 渠道 X 的审批通过率
SQL: SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0
     / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
     FROM dwd_loan_apply WHERE channel = 'X';
Rationale: 排除 PENDING；通过率 = APPROVED / 已结申请。
""".strip()


async def compose_c(
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """C 路径 — 调 LLM 自由生成 SQL。返回 (sql, rationale)."""
    user_prompt = render_prompt(
        "sql_composer_c",
        schema_ddl=_SCHEMA_DDL,
        user_query=user_query,
        parsed_intent_json=intent.model_dump_json(),
        few_shot_examples=_FEW_SHOT,
    )
    response = await llm.complete_json(
        system="你是 DuckDB SQL 生成器。严格按 JSON schema 输出。",
        user=user_prompt,
        schema=_ComposerCResponse,
        temperature=0.0,
    )
    return response.sql.strip(), f"C 路径 · LLM 生成 — {response.rationale}"
