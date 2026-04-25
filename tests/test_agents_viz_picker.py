"""Viz Picker — 规则优先；规则匹配不到才调 LLM."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.agents.viz_picker import pick_viz
from xs_abi.llm.mock import MockLLMClient


def test_rule_kpi_for_single_value():
    chart_type, option = pick_viz(["balance"], [[1234567]], "在贷余额")
    assert chart_type == "kpi"
    assert option["value"] == 1234567


def test_rule_line_for_time_series():
    rows = [["2026-01", 0.04], ["2026-02", 0.05], ["2026-03", 0.05]]
    chart_type, option = pick_viz(["month", "rate"], rows, "M3+ 趋势")
    assert chart_type == "line"
    assert option["xAxis"]["data"] == ["2026-01", "2026-02", "2026-03"]


def test_rule_bar_for_categorical():
    rows = [["CC", 100], ["CL", 200], ["AUTO", 50]]
    chart_type, option = pick_viz(["product", "amount"], rows, "产品分布")
    assert chart_type == "bar"


def test_rule_table_for_too_many_rows():
    rows = [[f"r{i}", i] for i in range(20)]
    chart_type, _ = pick_viz(["k", "v"], rows, "明细")
    assert chart_type == "table"


def test_rule_table_for_multi_columns():
    rows = [["a", 1, "x"]]
    chart_type, _ = pick_viz(["c1", "c2", "c3"], rows, "?")
    assert chart_type == "table"


@pytest.mark.asyncio
async def test_llm_fallback_when_no_rule_matches():
    """0 行 0 列 → 规则不命中 → 走 LLM."""
    class _Resp(BaseModel):
        chart_type: str
        reason: str
    mock = MockLLMClient(json_responses=[_Resp(chart_type="table", reason="no data")])
    chart_type, _ = await pick_viz([], [], "?", llm=mock)
    assert chart_type == "table"
