"""SQL Composer — A 模板路径（无 LLM）+ C 自由生成路径（LLM）."""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel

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


# ===== C 路径下面 Task 10 实现 =====

class _ComposerCResponse(BaseModel):
    sql: str
    rationale: str


async def compose_c(
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """C 路径 stub — Task 10 实现."""
    raise NotImplementedError
