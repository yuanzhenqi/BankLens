"""Phase 4k T4 + 4n S1: chart yAxis formatter + label config.

NiceGUI 约定 JS 必须放在 ':' 前缀的 key 上（见 dynamic_properties.js）。
- axisLabel.formatter 签名 (value) => string
- series.label.formatter 签名 (params) => string
"""
from xs_abi.app.components.result_chart import (
    _yaxis_formatter_js, _label_formatter_js, _line_option, _bar_option,
)


def test_rate_formatter_uses_percent():
    fmt = _yaxis_formatter_js("fpd_d7_rate")
    assert "100" in fmt and "%" in fmt
    assert not fmt.startswith(":"), "JS 不应以 : 开头（: 必须在 key 上）"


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


def test_yaxis_formatter_signature_is_value():
    """axisLabel 收到 (value) 不是 (params)。"""
    fmt = _yaxis_formatter_js("loan_amount")
    assert fmt.startswith("value =>")
    assert "params" not in fmt


def test_label_formatter_signature_is_params():
    """series.label 收到 (params)，须用 params.value。"""
    fmt = _label_formatter_js("loan_amount")
    assert fmt.startswith("params =>")
    assert "params.value" in fmt


def test_line_option_uses_colon_key_for_formatter():
    rows = [["2024-01", 0.04], ["2024-02", 0.05]]
    opt = _line_option(["month", "fpd_d7_rate"], rows)
    axis_label = opt["yAxis"]["axisLabel"]
    # NiceGUI 约定: ':formatter' key
    assert ":formatter" in axis_label
    assert "formatter" not in axis_label, "不应有非 : 前缀的 formatter（会被字面渲染）"
    assert "%" in axis_label[":formatter"]


def test_line_option_label_uses_params():
    rows = [["2024-01", 0.04]]
    opt = _line_option(["month", "fpd_d7_rate"], rows)
    label = opt["series"][0]["label"]
    assert label["show"] is False
    assert ":formatter" in label
    assert label[":formatter"].startswith("params =>")


def test_bar_option_uses_colon_key():
    rows = [["CC", 50000], ["CL", 100000]]
    opt = _bar_option(["product_type", "loan_amount"], rows, stacked=False)
    axis_label = opt["yAxis"]["axisLabel"]
    assert ":formatter" in axis_label
    assert "M" in axis_label[":formatter"]


def test_bar_stacked_option_uses_colon_key():
    rows = [["CC", "app", 50000], ["CC", "branch", 30000], ["CL", "app", 100000]]
    opt = _bar_option(["product_type", "channel", "loan_amount"], rows, stacked=True)
    axis_label = opt["yAxis"]["axisLabel"]
    assert ":formatter" in axis_label
