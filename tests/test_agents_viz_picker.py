"""Viz Picker — 规则优先；规则匹配不到才调 LLM."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.agents.viz_picker import pick_viz
from xs_abi.llm.mock import MockLLMClient


def test_rule_kpi_for_single_value():
    """Phase 4e: 单值 metric 默认走 bignumber（替代 kpi）；保留作为单值入口正向回归."""
    chart_type, option = pick_viz(["balance"], [[1234567]], "在贷余额")
    assert chart_type == "bignumber"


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


def test_rule_bar_stacked_for_multi_columns():
    """Phase 4c：3 列任何输入都先走 bar_stacked 规则（替代旧的 table 兜底）."""
    rows = [["a", 1, "x"]]
    chart_type, _ = pick_viz(["c1", "c2", "c3"], rows, "?")
    assert chart_type == "bar_stacked"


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
    """3 列：第 1 列含时间提示 → multi-line（按 cat2 分 series；时间维度优先 line 而非 stacked bar）."""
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
    series_names = {s["name"] for s in option["series"]}
    assert series_names == {"CC", "CL"}


def test_bar_stacked_for_two_categoricals():
    """3 列都是分类 → bar_stacked（第 1 列 x 轴，第 2 列做 stack）."""
    rows = [
        ["CC", "ONLINE", 100],
        ["CC", "OFFLINE", 50],
        ["CL", "ONLINE", 200],
        ["CL", "OFFLINE", 80],
    ]
    chart_type, option = pick_viz(["product_type", "channel", "amount"], rows, "?")
    assert chart_type == "bar_stacked"
    series = option["series"]
    assert all(s.get("stack") == "total" for s in series)
    series_names = {s["name"] for s in series}
    assert series_names == {"ONLINE", "OFFLINE"}


# ===== Phase 4c: pie / funnel / bar_stacked 新规则 =====

def test_pick_pie_for_categorical_dim_few_rows():
    """单维分类（在 _PIE_DIMS 内）+ 单数值 + 行数 ≤ 10 → pie."""
    chart_type, _ = pick_viz(
        columns=["product_type", "count"],
        rows=[["CC", 100], ["CL", 200]],
        user_query="?",
    )
    assert chart_type == "pie"


def test_pick_funnel_for_stage_dim():
    """stage 类维度（enter_stage） + 单数值 → funnel."""
    chart_type, _ = pick_viz(
        columns=["enter_stage", "count"],
        rows=[["M1", 100], ["M2", 50], ["M3", 10]],
        user_query="?",
    )
    assert chart_type == "funnel"


def test_pick_multi_line_for_three_columns_with_time_first():
    """三列时间首列 → multi-line（不再吞给 bar_stacked）."""
    chart_type, _ = pick_viz(
        columns=["month", "product_type", "amount"],
        rows=[["2026-01", "CC", 100], ["2026-01", "CL", 200]],
        user_query="?",
    )
    assert chart_type == "line"


def test_pick_bar_stacked_caps_at_30_rows():
    """3 列分类×分类 行数 > 30 → 不命中 stacked，落 table 兜底."""
    rows = [[f"city{i}", "CC", 100] for i in range(35)]  # 35 行 > 30
    chart_type, _ = pick_viz(
        columns=["city", "product_type", "amount"],
        rows=rows,
        user_query="?",
    )
    assert chart_type == "table"


def test_pick_funnel_takes_precedence_over_pie():
    """exit_reason 同时在 _PIE_DIMS 和 _FUNNEL_DIMS — funnel 应胜出（更精确）."""
    chart_type, _ = pick_viz(
        columns=["exit_reason", "count"],
        rows=[["recovered", 100], ["written_off", 30]],
        user_query="?",
    )
    assert chart_type == "funnel"


# ===== Phase 4d: heatmap (vintage) =====

def test_pick_heatmap_for_vintage_metric():
    """vintage metric 6 列输出 → heatmap."""
    from xs_abi.agents.viz_picker import pick_viz
    from xs_abi.agents.state import ParsedIntent
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    rows = [("2025-01-01", 0, "all", 0.0, 1.0, 100)]
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    chart_type, _ = pick_viz(columns, rows, "vintage 表现", intent=intent)
    assert chart_type == "heatmap"


def test_no_heatmap_when_metric_not_vintage():
    """非 vintage metric 即使列形态相同也不走 heatmap（误判保护）."""
    from xs_abi.agents.viz_picker import pick_viz
    from xs_abi.agents.state import ParsedIntent
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    rows = [("2025-01-01", 0, "all", 0.0, 1.0, 100)]
    intent = ParsedIntent(metrics=["overdue_rate_m3"])  # 非 vintage
    chart_type, _ = pick_viz(columns, rows, "?", intent=intent)
    assert chart_type != "heatmap"


# ===== Phase 4e: bignumber (单值 metric 默认) =====

def test_pick_bignumber_for_single_value():
    """单值 metric (1 row, 1 col, 数值非 None) → bignumber 替代 kpi 默认."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, opt = pick_viz(
        columns=["count"],
        rows=[[12345]],
        user_query="客户总数",
    )
    assert chart_type == "bignumber"


def test_no_bignumber_for_null_value():
    """rows[0][0] is None → 不走 bignumber，落 fallback."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["count"],
        rows=[[None]],
        user_query="?",
    )
    assert chart_type != "bignumber"


def test_no_bignumber_for_multi_row():
    """多行不走 bignumber."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["month", "amount"],
        rows=[["2026-01", 100], ["2026-02", 200]],
        user_query="?",
    )
    assert chart_type != "bignumber"
