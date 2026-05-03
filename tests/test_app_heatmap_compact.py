"""Phase 4j T1: _heatmap_option compact 模式."""
from xs_abi.app.components.result_chart import _heatmap_option

_COLS = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
_ROWS = [
    ["2024-01-01", 0, "all", 0.01, 1500000, 100],
    ["2024-01-01", 1, "all", 0.02, 1500000, 100],
    ["2024-02-01", 0, "all", 0.015, 2000000, 120],
]


def test_compact_uses_smaller_fontsize():
    opt = _heatmap_option(_COLS, _ROWS, compact=True)
    assert opt["series"][0]["label"]["fontSize"] == 7
    assert opt["yAxis"]["axisLabel"]["fontSize"] == 9


def test_default_uses_normal_fontsize():
    opt = _heatmap_option(_COLS, _ROWS, compact=False)
    assert opt["series"][0]["label"]["fontSize"] == 9
    assert opt["yAxis"]["axisLabel"]["fontSize"] == 11


def test_compact_yaxis_label_uses_newline():
    """compact 模式 Y 轴 label 用 \\n 分隔 cohort 和金额（不是空格）."""
    cohort_amounts = {"2024-01-01": 1500000, "2024-02-01": 2000000}
    opt = _heatmap_option(_COLS, _ROWS, cohort_amounts=cohort_amounts, compact=True)
    yaxis_data = opt["yAxis"]["data"]
    assert any("\n" in lbl for lbl in yaxis_data)


def test_default_yaxis_label_uses_space():
    cohort_amounts = {"2024-01-01": 1500000}
    opt = _heatmap_option(_COLS, _ROWS, cohort_amounts=cohort_amounts, compact=False)
    yaxis_data = opt["yAxis"]["data"]
    # 至少一个 label 含两个空格分隔（"YYYY-MM-DD  ¥X.XM"）
    assert any("  " in lbl for lbl in yaxis_data)


def test_compact_grid_smaller_left():
    opt = _heatmap_option(_COLS, _ROWS, compact=True)
    assert opt["grid"]["left"] == 70
    assert opt["grid"]["bottom"] == 60


def test_default_grid_normal():
    opt = _heatmap_option(_COLS, _ROWS, compact=False)
    assert opt["grid"]["left"] == 100
    assert opt["grid"]["bottom"] == 80
