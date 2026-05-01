"""Viz Picker — 规则优先，LLM 兜底.

注意: pick_viz 同时支持同步与异步调用：
- 不传 llm 时同步返回（规则匹配命中场景，覆盖 90%）
- 传 llm 时异步（仅当规则不命中才会真调 LLM）
"""
from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.llm.base import LLMClient


_TIME_HINTS = ("date", "month", "year", "quarter", "时间", "日期", "月")

# Phase 4c：饼图候选维度（单维分类构成 ≤10）
_PIE_DIMS = {
    "product_type", "channel", "region", "gender", "income_level",
    "age_bin", "credit_score_bin", "tag_group", "exit_reason",
    "decision", "score_bin", "model_name", "loan_status",
}

# Phase 4c：漏斗候选维度（stage 流失类）
_FUNNEL_DIMS = {"enter_stage", "decision", "apply_status", "exit_reason"}

# Phase 4d：vintage metric 前缀（用于 _rule_heatmap 识别）
_VINTAGE_METRIC_PREFIXES = ("vintage_",)


class _VizResponse(BaseModel):
    chart_type: str
    reason: str = ""


def pick_viz(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient | None = None,
    intent=None,  # ParsedIntent，用于 vintage 等需要看 metric 名的规则
) -> Any:
    """返回 (chart_type, echarts_option)；llm 传入时未命中规则会异步调用."""
    rule_result = _try_rules(columns, rows, intent=intent)
    if rule_result is not None:
        return rule_result

    if llm is None:
        return "table", _table_option(columns, rows)

    return _llm_fallback(columns, rows, user_query, llm)


def _rule_heatmap(columns: list[str], rows: list[list], intent) -> tuple[str, dict] | None:
    """vintage metric 输出（6 列含 cohort/mob/segment/dpd_rate/cohort_amount/cohort_count）→ heatmap."""
    expected_cols = {"cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"}
    if intent and set(columns) >= expected_cols and rows:
        if any(m.startswith(_VINTAGE_METRIC_PREFIXES)
               for m in (intent.metrics or [])):
            from xs_abi.app.components.result_chart import build_echart_option
            return "heatmap", build_echart_option(columns, rows, "heatmap")
    return None


def _rule_funnel(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    """stage 类维度（M1→M2→M3 或 APPLY/REJECT/PENDING）+ 单数值 → funnel."""
    if len(columns) == 2 and rows and columns[0] in _FUNNEL_DIMS:
        from xs_abi.app.components.result_chart import build_echart_option
        return "funnel", build_echart_option(columns, rows, "funnel")
    return None


def _rule_pie(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    """单维分类（categorical）+ 单数值 + 行数 ≤ 10 → pie."""
    if len(columns) == 2 and 1 <= len(rows) <= 10 and columns[0] in _PIE_DIMS:
        from xs_abi.app.components.result_chart import build_echart_option
        return "pie", build_echart_option(columns, rows, "pie")
    return None


def _rule_multi_line(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    """3 列时间首列 → multi-line（按 cat2 分 series）."""
    if len(columns) == 3 and rows and len(rows) <= 50:
        c0_lower = columns[0].lower()
        if any(h in c0_lower for h in _TIME_HINTS):
            return "line", _multi_line_option(columns, rows)
    return None


def _rule_bar_stacked(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    """二维拆分（dim × dim × value，三列，非时间首列，≤30 行）→ bar_stacked."""
    if len(columns) == 3 and 1 <= len(rows) <= 30:
        c0_lower = columns[0].lower()
        if not any(h in c0_lower for h in _TIME_HINTS):
            from xs_abi.app.components.result_chart import build_echart_option
            return "bar_stacked", build_echart_option(columns, rows, "bar_stacked")
    return None


def _rule_bignumber(columns, rows) -> tuple[str, dict] | None:
    """单值 metric (1 row, 1 数值列，非 None) → bignumber（视觉更冲击的 KPI）."""
    if (
        len(rows) == 1
        and len(columns) == 1
        and rows[0]
        and rows[0][0] is not None
    ):
        from xs_abi.app.components.result_chart import build_echart_option
        return "bignumber", build_echart_option(columns, rows, "bignumber")
    return None


def _try_rules(columns: list[str], rows: list[list], intent=None) -> tuple[str, dict] | None:
    n_rows = len(rows)
    n_cols = len(columns)
    if n_rows == 0 or n_cols == 0:
        return None
    # Phase 4d: heatmap (vintage) 优先级最高 — 需 intent
    result = _rule_heatmap(columns, rows, intent)
    if result is not None:
        return result
    # Phase 4c 新规则（funnel > pie > multi-line(时间×维) > bar_stacked(维×维)，时间维度让位 multi-line）
    for rule in (_rule_funnel, _rule_pie, _rule_multi_line, _rule_bar_stacked, _rule_bignumber):
        result = rule(columns, rows)
        if result is not None:
            return result
    if n_rows == 1 and n_cols == 1:
        return "kpi", {"value": rows[0][0], "label": columns[0]}
    if n_cols == 2 and n_rows <= 50:
        c0_lower = columns[0].lower()
        if any(h in c0_lower for h in _TIME_HINTS):
            return "line", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "line"}],
            }
        if n_rows <= 10:
            return "bar", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "bar"}],
            }
    return "table", _table_option(columns, rows)


def _table_option(columns: list[str], rows: list[list]) -> dict:
    return {"columns": columns, "rows": rows}


def _multi_line_option(columns: list[str], rows: list[list]) -> dict:
    """3 列 [time, category, value] → 按 category 分 series 的 line chart."""
    x_vals = sorted({r[0] for r in rows})
    series_keys = sorted({r[1] for r in rows})
    series = [{
        "name": k,
        "type": "line",
        "data": [
            next((r[2] for r in rows if r[0] == x and r[1] == k), None)
            for x in x_vals
        ],
    } for k in series_keys]
    return {
        "xAxis": {"type": "category", "data": x_vals},
        "yAxis": {"type": "value"},
        "legend": {"data": series_keys},
        "series": series,
    }


def _stacked_bar_option(columns: list[str], rows: list[list]) -> dict:
    """3 列 [cat1, cat2, value] → cat1 为 x 轴，cat2 做 stack."""
    x_vals = sorted({r[0] for r in rows})
    stack_keys = sorted({r[1] for r in rows})
    series = [{
        "name": k, "type": "bar", "stack": "total",
        "data": [
            next((r[2] for r in rows if r[0] == x and r[1] == k), 0)
            for x in x_vals
        ],
    } for k in stack_keys]
    return {
        "xAxis": {"type": "category", "data": x_vals},
        "yAxis": {"type": "value"},
        "legend": {"data": stack_keys},
        "series": series,
    }


async def _llm_fallback(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient,
) -> tuple[str, dict]:
    user_prompt = render_prompt(
        "viz_picker",
        user_query=user_query,
        columns_json=json.dumps(columns, ensure_ascii=False),
        rows_preview_json=json.dumps(rows[:5], ensure_ascii=False, default=str),
    )
    resp = await llm.complete_json(
        system="你是数据可视化助手。严格 JSON。",
        user=user_prompt,
        schema=_VizResponse,
        temperature=0.0,
    )
    valid = ("kpi", "bignumber", "line", "bar", "bar_stacked", "pie", "funnel", "heatmap", "table")
    chart_type = resp.chart_type if resp.chart_type in valid else "table"
    return chart_type, _table_option(columns, rows)
