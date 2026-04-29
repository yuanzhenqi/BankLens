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
