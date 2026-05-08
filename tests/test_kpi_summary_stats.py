"""Phase 4k T3: KPI big number summary stats."""
from xs_abi.app.components.kpi_bundle_view import _summary_stats, _detect_col_type_from_name


def test_detect_rate_col():
    assert _detect_col_type_from_name("fpd_d7_rate") == "rate"
    assert _detect_col_type_from_name("approval_rate") == "rate"
    assert _detect_col_type_from_name("utilization") == "rate"
    assert _detect_col_type_from_name("share_dim") == "rate"


def test_detect_amount_col():
    assert _detect_col_type_from_name("loan_amount") == "amount"
    assert _detect_col_type_from_name("principal_balance") == "amount"


def test_detect_count_default():
    assert _detect_col_type_from_name("apply_count") == "count"
    assert _detect_col_type_from_name("customer_id") == "count"  # 默认归 count


def test_summary_single_row():
    """单行 → 唯一值，无副显."""
    main, sub = _summary_stats([[0.05]], value_col=0, col_name="fpd_d7_rate")
    assert sub is None


def test_summary_rate_avg_and_latest():
    """rate 类 → 平均 + 最近."""
    rows = [[0.04], [0.05], [0.06], [0.07]]
    main, sub = _summary_stats(rows, value_col=0, col_name="fpd_d7_rate")
    assert "平均" in main
    assert sub is not None
    assert "最近" in sub
    # 平均 = (0.04+0.05+0.06+0.07)/4 = 0.055 → 5.50%
    assert "5" in main


def test_summary_amount_total_and_avg():
    """amount 类 → 总计 + 平均."""
    rows = [[1000000], [2000000], [3000000]]
    main, sub = _summary_stats(rows, value_col=0, col_name="loan_amount")
    assert "总计" in main
    assert sub is not None
    assert "平均" in sub
    # total = 6M, avg = 2M
    assert "6" in main


def test_summary_count_total_and_avg():
    """count 类 → 总计 + 平均."""
    rows = [[100], [200], [300]]
    main, sub = _summary_stats(rows, value_col=0, col_name="apply_count")
    assert "总计" in main
    assert "平均" in sub
    assert "600" in main


def test_summary_empty_rows():
    main, sub = _summary_stats([], value_col=0, col_name="x")
    assert main == "—"
    assert sub is None


def test_summary_skip_none_values():
    """跳过 None 值，不参与统计."""
    rows = [[0.05], [None], [0.07]]
    main, sub = _summary_stats(rows, value_col=0, col_name="fpd_d7_rate")
    assert main != "—"  # 还是有 2 个有效值
