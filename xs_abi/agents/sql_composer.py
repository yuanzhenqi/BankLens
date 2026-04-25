"""SQL Composer — A 模板路径（无 LLM）+ C 自由生成路径（LLM）."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.data.metric_sql import METRIC_SQL
from xs_abi.llm.base import LLMClient


def compose_a(intent: ParsedIntent, linked: list[LinkedMetric]) -> tuple[str, str]:
    """A 路径 — 用 metric_sql.METRIC_SQL 模板 + intent 渲染 SQL.

    返回 (sql, rationale)。失败抛 KeyError（metric 不在治理库）.
    """
    if not linked:
        raise ValueError("compose_a requires at least one LinkedMetric")
    metric_name = linked[0].name

    # 时间序列变体：dimensions 含时间维度且 granularity=month → GROUP BY month
    if metric_name == "overdue_rate_m3" and intent.dimensions and intent.granularity == "month":
        return _compose_overdue_rate_trend(intent), "A 路径 · M3+ 月度趋势模板"

    # 标量变体 — 直接复用 metric_sql.py 的 lambda
    filters = _build_filters(intent, metric_name)
    sql_template = METRIC_SQL[metric_name]  # 不存在抛 KeyError
    sql = sql_template(filters).strip()
    return sql, f"A 路径 · 模板 {metric_name}"


def _build_filters(intent: ParsedIntent, metric_name: str) -> dict[str, str]:
    """根据 metric 需要的占位符把 intent 翻译成 metric_sql.lambda 的 filters dict."""
    f: dict[str, str] = dict(intent.filters)  # 透传业务 filter（product_type 等）
    tr = intent.time_range
    if metric_name in ("overdue_rate_m3", "principal_balance", "model_v2_ks"):
        # scalar at single date
        f.setdefault("stat_date", (tr or {}).get("end") or _today())
    elif metric_name in ("new_loan_amount", "approval_rate"):
        # 月份字符串 'YYYY-MM'
        if tr and tr.get("start"):
            f["month"] = tr["start"][:7]
        else:
            f.setdefault("month", _today()[:7])
    elif metric_name == "collection_recovery_rate":
        f.setdefault("enter_stage", intent.filters.get("enter_stage", "M3"))
    return f


def _today() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d")


def _compose_overdue_rate_trend(intent: ParsedIntent) -> str:
    """M3+ 按月趋势（time series 变体）— 用于 dimension=stat_date 场景."""
    f = intent.filters
    tr = intent.time_range or {"start": "2025-04-01", "end": "2026-03-31"}
    where_product = (
        f"AND product_type = '{f['product_type']}'" if "product_type" in f else ""
    )
    return (
        "SELECT\n"
        "    strftime(stat_date, '%Y-%m') AS month,\n"
        "    SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)\n"
        "    / NULLIF(SUM(principal_balance), 0) AS overdue_rate_m3\n"
        "FROM dws_loan_daily_snapshot\n"
        "WHERE loan_status IN ('NORMAL', 'OVERDUE')\n"
        f"  {where_product}\n"
        f"  AND stat_date BETWEEN DATE '{tr['start']}' AND DATE '{tr['end']}'\n"
        "GROUP BY 1\n"
        "ORDER BY 1"
    )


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
