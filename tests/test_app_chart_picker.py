from __future__ import annotations

from xs_abi.app.components.result_chart import build_echart_option


def test_kpi_for_single_value():
    opt = build_echart_option(
        columns=["m3_rate"], rows=[[0.0231]], chart_type="kpi"
    )
    # KPI 用 graphic text 显示，option 至少应包含 graphic
    assert "graphic" in opt or "title" in opt


def test_line_for_time_series():
    opt = build_echart_option(
        columns=["month", "rate"],
        rows=[["2026-04", 0.023], ["2026-05", 0.025], ["2026-06", 0.027]],
        chart_type="line",
    )
    assert opt["xAxis"]["type"] == "category"
    assert opt["series"][0]["type"] == "line"
    assert len(opt["series"][0]["data"]) == 3


def test_bar_for_categorical():
    opt = build_echart_option(
        columns=["channel", "amount"],
        rows=[["app", 100], ["branch", 80], ["third_party", 60]],
        chart_type="bar",
    )
    assert opt["series"][0]["type"] == "bar"


def test_table_fallback():
    """chart_type='table' 应返回特殊标记表示不画图."""
    opt = build_echart_option(
        columns=["a", "b"], rows=[[1, 2]], chart_type="table",
    )
    assert opt == {} or opt.get("_skip", False)
