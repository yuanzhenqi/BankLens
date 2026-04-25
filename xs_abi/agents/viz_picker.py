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


class _VizResponse(BaseModel):
    chart_type: str
    reason: str = ""


def pick_viz(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient | None = None,
) -> Any:
    """返回 (chart_type, echarts_option)；llm 传入时未命中规则会异步调用."""
    rule_result = _try_rules(columns, rows)
    if rule_result is not None:
        return rule_result

    if llm is None:
        return "table", _table_option(columns, rows)

    # async fallback
    return _llm_fallback(columns, rows, user_query, llm)


def _try_rules(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    n_rows = len(rows)
    n_cols = len(columns)
    if n_rows == 0 or n_cols == 0:
        return None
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
    chart_type = resp.chart_type if resp.chart_type in ("kpi", "line", "bar", "table") else "table"
    return chart_type, _table_option(columns, rows)
