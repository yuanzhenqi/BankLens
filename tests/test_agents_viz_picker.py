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


# ===== Phase 4a: 二维交叉 =====

def test_multi_line_for_time_x_categorical():
    """3 列：第 1 列含时间提示 → multi-line（按第 2 列做 series）."""
    rows = [
        ["2026-01", "CC", 100],
        ["2026-01", "CL", 200],
        ["2026-02", "CC", 110],
        ["2026-02", "CL", 220],
        ["2026-03", "CC", 120],
        ["2026-03", "CL", 250],
    ]
    chart_type, option = pick_viz(["month", "product_type", "amount"], rows, "?")
    assert chart_type == "line"
    assert "series" in option
    assert len(option["series"]) == 2  # CC + CL
    series_names = {s["name"] for s in option["series"]}
    assert series_names == {"CC", "CL"}


def test_stacked_bar_for_two_categoricals():
    """3 列都是分类 → stacked bar（第 1 列 x 轴，第 2 列做 stack）."""
    rows = [
        ["CC", "ONLINE", 100],
        ["CC", "OFFLINE", 50],
        ["CL", "ONLINE", 200],
        ["CL", "OFFLINE", 80],
    ]
    chart_type, option = pick_viz(["product_type", "channel", "amount"], rows, "?")
    assert chart_type == "bar"
    series = option["series"]
    assert all(s.get("stack") == "total" for s in series)
    series_names = {s["name"] for s in series}
    assert series_names == {"ONLINE", "OFFLINE"}


def test_multi_line_too_many_rows_falls_back_to_table():
    """3 列 + 时间，但行数 > 50 → 不画 multi-line。"""
    rows = [[f"2026-01-{i:02d}", "X", i] for i in range(1, 25)] + [
        [f"2026-01-{i:02d}", "Y", i] for i in range(1, 28)
    ]
    chart_type, _ = pick_viz(["date", "category", "value"], rows, "?")
    assert chart_type == "table"


def test_3col_no_time_no_category_match_table():
    """3 列但行数 > 30 → 也走 table。"""
    rows = [[f"a{i}", f"b{i}", i] for i in range(35)]
    chart_type, _ = pick_viz(["c1", "c2", "v"], rows, "?")
    assert chart_type == "table"
