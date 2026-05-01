"""新图表 ECharts option 渲染测试 (Phase 4c Task 19)."""
from __future__ import annotations

from xs_abi.app.components.result_chart import build_echart_option


def test_pie_option():
    opt = build_echart_option(
        columns=["product_type", "count"],
        rows=[["CC", 100], ["CL", 200], ["AUTO", 50]],
        chart_type="pie",
    )
    assert opt["series"][0]["type"] == "pie"
    assert len(opt["series"][0]["data"]) == 3
    assert opt["graphic"][0]["style"]["text"]  # 中心总数


def test_funnel_option_sorted_descending():
    opt = build_echart_option(
        columns=["enter_stage", "count"],
        rows=[["M1", 30], ["M2", 100], ["M3", 10]],
        chart_type="funnel",
    )
    series = opt["series"][0]
    assert series["type"] == "funnel"
    # 验证已按 value 降序：M2(100) → M1(30) → M3(10)
    assert [d["name"] for d in series["data"]] == ["M2", "M1", "M3"]


def test_bar_stacked():
    opt = build_echart_option(
        columns=["month", "product_type", "amount"],
        rows=[
            ["2026-01", "CC", 100],
            ["2026-01", "CL", 200],
            ["2026-02", "CC", 150],
            ["2026-02", "CL", 250],
        ],
        chart_type="bar_stacked",
    )
    assert len(opt["series"]) == 2  # 2 product_type
    for s in opt["series"]:
        assert s["stack"] == "total"


def test_bignumber():
    opt = build_echart_option(
        columns=["count"], rows=[[12345]],
        chart_type="bignumber",
    )
    assert opt["graphic"][0]["style"]["fontSize"] == 64


def test_pie_empty_rows_skips():
    opt = build_echart_option(["dim", "v"], [], "pie")
    assert opt == {"_skip": True}


def test_bar_default_unchanged():
    """回归：原有 bar 单维行为不应变."""
    opt = build_echart_option(
        columns=["month", "amount"],
        rows=[["2026-01", 100], ["2026-02", 150]],
        chart_type="bar",
    )
    assert opt["series"][0]["type"] == "bar"
    # 必须没有 stack 字段，或 stack 字段不存在/为空
    assert opt["series"][0].get("stack") in (None, "")


def test_heatmap_basic():
    """vintage 6 列结果 → heatmap option（segment='all' filter）."""
    from xs_abi.app.components.result_chart import build_echart_option
    rows = [
        ("2025-01-01", 0, "all", 0.0, 1000000.0, 100),
        ("2025-01-01", 1, "all", 0.05, 1000000.0, 100),
        ("2025-01-01", 2, "all", 0.10, 1000000.0, 100),
        ("2025-02-01", 0, "all", 0.0, 800000.0, 80),
        ("2025-02-01", 1, "all", 0.04, 800000.0, 80),
    ]
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    opt = build_echart_option(columns, rows, "heatmap")
    assert opt["series"][0]["type"] == "heatmap"
    assert "visualMap" in opt
    # X 轴 MOB
    assert opt["xAxis"]["data"] == ["0", "1", "2"]
    # Y 轴 cohort 倒序（最新在顶）
    assert "2025-02" in opt["yAxis"]["data"][0]
    assert "2025-01" in opt["yAxis"]["data"][1]


def test_heatmap_filters_segment_default_all():
    """多 segment 时只渲染 'all' 段（默认）."""
    from xs_abi.app.components.result_chart import build_echart_option
    rows = [
        ("2025-01-01", 1, "all", 0.05, 1.0, 100),
        ("2025-01-01", 1, "branch", 0.04, 1.0, 50),
        ("2025-01-01", 1, "app", 0.06, 1.0, 50),
    ]
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    opt = build_echart_option(columns, rows, "heatmap")
    series_data = opt["series"][0]["data"]
    # 只有 'all' 段被渲染：1 个 cell
    assert len(series_data) == 1


def test_heatmap_empty_rows_skips():
    from xs_abi.app.components.result_chart import build_echart_option
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    opt = build_echart_option(columns, [], "heatmap")
    assert opt == {"_skip": True}
