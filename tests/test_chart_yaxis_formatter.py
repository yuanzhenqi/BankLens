"""Phase 4k T4: chart yAxis formatter + label config."""
from xs_abi.app.components.result_chart import (
    _yaxis_formatter_js, _line_option, _bar_option,
)


def test_rate_formatter_uses_percent():
    fmt = _yaxis_formatter_js("fpd_d7_rate")
    assert "100" in fmt and "%" in fmt


def test_amount_formatter_uses_M_K():
    fmt = _yaxis_formatter_js("loan_amount")
    assert "M" in fmt and "K" in fmt
    assert "¥" in fmt


def test_count_formatter_uses_locale():
    fmt = _yaxis_formatter_js("apply_count")
    assert "toLocaleString" in fmt


def test_default_value_col_count():
    fmt = _yaxis_formatter_js("value")
    assert "toLocaleString" in fmt


def test_line_option_has_yaxis_formatter():
    rows = [["2024-01", 0.04], ["2024-02", 0.05]]
    opt = _line_option(["month", "fpd_d7_rate"], rows)
    assert "axisLabel" in opt["yAxis"]
    assert "formatter" in opt["yAxis"]["axisLabel"]
    # rate metric → formatter 含 %
    assert "%" in opt["yAxis"]["axisLabel"]["formatter"]


def test_line_option_label_default_hidden():
    rows = [["2024-01", 0.04]]
    opt = _line_option(["month", "fpd_d7_rate"], rows)
    label = opt["series"][0]["label"]
    assert label["show"] is False
    # 但 formatter 已配置好（toggle 后能立即生效）
    assert "formatter" in label


def test_bar_option_has_formatter():
    rows = [["CC", 50000], ["CL", 100000]]
    opt = _bar_option(["product_type", "loan_amount"], rows, stacked=False)
    assert "formatter" in opt["yAxis"]["axisLabel"]
    assert "M" in opt["yAxis"]["axisLabel"]["formatter"]


def test_bar_stacked_option_has_formatter():
    rows = [["CC", "app", 50000], ["CC", "branch", 30000], ["CL", "app", 100000]]
    opt = _bar_option(["product_type", "channel", "loan_amount"], rows, stacked=True)
    assert "formatter" in opt["yAxis"]["axisLabel"]
