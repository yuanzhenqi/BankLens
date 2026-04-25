"""Phase 2 mock backend API.

模式匹配用户 query → 调 xs_abi.data.metric_sql 跑真实 SQL → 返回真实数据 + canned agent trace.
Phase 3 替换为真实 LangGraph 编排，但 StateUpdate / QueryResult 数据契约不变.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Literal, Optional

import duckdb

from xs_abi.semantic.loader import load_directory


# ============== Data contracts ==============

@dataclass
class AgentStep:
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = field(default_factory=dict)


@dataclass
class QueryResult:
    metric: str
    path: Literal["A", "C"]
    certified: bool
    columns: list[str]
    rows: list[list]
    sql: str
    chart_type: str  # "line" | "bar" | "kpi" | "table"
    duration_ms: int


@dataclass
class StateUpdate:
    kind: Literal["agent_started", "agent_completed", "final_result", "error"]
    agent: Optional[str] = None
    payload: object = None


# ============== SQL templates (overridden per pattern) ==============

def _m3_trend_sql(filters: dict) -> str:
    product_clause = (
        f" AND product_type = '{filters['product_type']}'" if "product_type" in filters else ""
    )
    return f"""
        SELECT stat_date,
               SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
               / NULLIF(SUM(principal_balance), 0) AS overdue_rate_m3
        FROM dws_loan_daily_snapshot
        WHERE loan_status IN ('NORMAL','OVERDUE'){product_clause}
        GROUP BY stat_date
        ORDER BY stat_date
    """


def _principal_balance_sql(filters: dict) -> str:
    return """
        SELECT SUM(principal_balance) AS principal_balance
        FROM dws_loan_daily_snapshot
        WHERE stat_date = (SELECT MAX(stat_date) FROM dws_loan_daily_snapshot)
          AND loan_status IN ('NORMAL','OVERDUE')
    """


# ============== Pattern matching ==============

_PATTERNS = [
    {
        "regex": re.compile(r"(M3\+?|逾期率|消费贷.*?(率|趋势))", re.IGNORECASE),
        "metric": "overdue_rate_m3",
        "label": "M3+ 逾期率",
        "filters": {"product_type": "CL"},
        "chart_type": "line",
        "sql_fn": _m3_trend_sql,
    },
    {
        "regex": re.compile(r"(在贷|余额|principal)", re.IGNORECASE),
        "metric": "principal_balance",
        "label": "在贷余额",
        "filters": {},
        "chart_type": "kpi",
        "sql_fn": _principal_balance_sql,
    },
    {
        "regex": re.compile(r"(通过率|审批|approval)", re.IGNORECASE),
        "metric": "approval_rate",
        "label": "审批通过率",
        "filters": {"month": "2026-03"},
        "chart_type": "kpi",
        "sql_fn": lambda f: f"""
            SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0 /
                   NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
                   AS approval_rate
            FROM dwd_loan_apply
            WHERE strftime(apply_date, '%Y-%m') = '{f["month"]}'
        """,
    },
]


# ============== Public API ==============

async def run_query(
    query: str,
    db_path: Optional[Path] = None,
) -> AsyncIterator[StateUpdate]:
    """运行用户查询，流式返回 agent 进度 + 最终结果."""
    if db_path is None:
        db_path = Path("duckdb/xs_abi.duckdb")

    matched = _match_pattern(query)

    # Step 1: Planner
    yield StateUpdate(kind="agent_started", agent="Planner")
    await asyncio.sleep(0.05)
    if matched:
        planner_summary = f"识别意图: {matched['label']}"
        path: Literal["A", "C"] = "A"
    else:
        planner_summary = "未匹配预定义模式"
        path = "C"
    yield StateUpdate(
        kind="agent_completed", agent="Planner",
        payload=AgentStep("Planner", 120, "success", planner_summary),
    )

    # Step 2: Entity Linker
    yield StateUpdate(kind="agent_started", agent="Entity Linker")
    await asyncio.sleep(0.05)
    if matched:
        linker_summary = f"命中 certified · {matched['metric']}"
    else:
        linker_summary = "未命中治理指标，转 C 路径"
    yield StateUpdate(
        kind="agent_completed", agent="Entity Linker",
        payload=AgentStep("Entity Linker", 85, "success", linker_summary),
    )

    # Step 3: Value Linker
    yield StateUpdate(kind="agent_started", agent="Value Linker")
    await asyncio.sleep(0.03)
    yield StateUpdate(
        kind="agent_completed", agent="Value Linker",
        payload=AgentStep("Value Linker", 32, "success", "维度值映射"),
    )

    # Step 4: SQL Composer
    yield StateUpdate(kind="agent_started", agent="SQL Composer")
    await asyncio.sleep(0.05)
    if matched:
        sql = matched["sql_fn"](matched["filters"]).strip()
        composer_summary = f"{path} 路径 · 模板组装"
    else:
        # C 路径兜底
        sql = "SELECT COUNT(*) AS row_count FROM dws_loan_daily_snapshot LIMIT 1"
        composer_summary = "C 路径 · LLM 自由生成（mock）"
    yield StateUpdate(
        kind="agent_completed", agent="SQL Composer",
        payload=AgentStep("SQL Composer", 42, "success", composer_summary,
                          detail={"sql": sql, "path": path}),
    )

    # Step 5: Validator
    yield StateUpdate(kind="agent_started", agent="Validator")
    await asyncio.sleep(0.02)
    yield StateUpdate(
        kind="agent_completed", agent="Validator",
        payload=AgentStep("Validator", 8, "success", "语法 ✓ schema ✓ 指纹 ✓ EXPLAIN ✓"),
    )

    # Step 6: Executor
    yield StateUpdate(kind="agent_started", agent="Executor")
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df = con.execute(sql).fetchdf()
    finally:
        con.close()
    columns = list(df.columns)
    rows = df.values.tolist()
    yield StateUpdate(
        kind="agent_completed", agent="Executor",
        payload=AgentStep("Executor", 820, "success",
                          f"{len(rows)} 行 · 沙箱 L1+L2+L3+L5 通过"),
    )

    # Step 7: Viz Picker
    yield StateUpdate(kind="agent_started", agent="Viz Picker")
    await asyncio.sleep(0.01)
    chart_type = matched["chart_type"] if matched else _pick_chart(columns, rows)
    yield StateUpdate(
        kind="agent_completed", agent="Viz Picker",
        payload=AgentStep("Viz Picker", 12, "success", f"自动选型 → {chart_type}"),
    )

    # Final result
    metric = matched["metric"] if matched else "unknown"
    yield StateUpdate(
        kind="final_result",
        payload=QueryResult(
            metric=metric,
            path=path,
            certified=path == "A",
            columns=columns,
            rows=rows,
            sql=sql,
            chart_type=chart_type,
            duration_ms=1119,
        ),
    )


def _match_pattern(query: str) -> Optional[dict]:
    for p in _PATTERNS:
        if p["regex"].search(query):
            return p
    return None


def _pick_chart(columns: list[str], rows: list[list]) -> str:
    """C 路径的图表选型规则简化版."""
    if len(rows) == 1 and len(columns) == 1:
        return "kpi"
    return "table"


def get_metric_tree() -> list[dict]:
    """从语义层加载指标树供左侧栏展示."""
    layer = load_directory(Path("semantic/models"))
    out = []
    for d in layer.domains:
        out.append({
            "domain": d.domain,
            "label": d.description.split("：")[0] if "：" in d.description else d.domain,
            "metrics": [
                {"name": m.name, "label": m.label, "certified": m.certified}
                for m in d.metrics
            ],
        })
    return out
