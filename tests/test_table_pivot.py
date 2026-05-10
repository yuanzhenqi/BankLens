"""Phase 4o S3: result_table pivot 检测 + 渲染."""
from xs_abi.app.components.result_table import is_pivotable, pivot_3col


def test_pivotable_classic_3col():
    cols = ["apply_month", "product_type", "fpd_d1_rate"]
    rows = [
        ["2024-01", "CC", 0.05], ["2024-01", "CL", 0.04], ["2024-01", "AUTO", 0.03],
        ["2024-02", "CC", 0.06], ["2024-02", "CL", 0.05], ["2024-02", "AUTO", 0.04],
    ]
    assert is_pivotable(cols, rows)


def test_not_pivotable_too_few_rows():
    cols = ["month", "product", "rate"]
    rows = [["2024-01", "CC", 0.05], ["2024-01", "CL", 0.04]]
    assert not is_pivotable(cols, rows)


def test_not_pivotable_too_many_dim_values():
    cols = ["month", "city", "rate"]
    rows = [[f"2024-{i:02d}", f"city_{j}", 0.05] for i in range(1, 4) for j in range(20)]
    assert not is_pivotable(cols, rows)


def test_not_pivotable_2col():
    cols = ["month", "rate"]
    rows = [[f"2024-{i:02d}", 0.05] for i in range(1, 13)]
    assert not is_pivotable(cols, rows)


def test_not_pivotable_metric_not_numeric():
    cols = ["month", "product", "label"]
    rows = [["2024-01", "CC", "good"]] * 6
    assert not is_pivotable(cols, rows)


def test_pivot_3col_correctness():
    cols = ["month", "product", "rate"]
    rows = [
        ["2024-01", "CC", 0.05], ["2024-01", "CL", 0.04],
        ["2024-02", "CC", 0.06], ["2024-02", "CL", 0.05],
        ["2024-03", "CC", 0.07], ["2024-03", "CL", 0.06],
    ]
    pcols, prows = pivot_3col(cols, rows)
    assert pcols == ["month", "CC", "CL"]
    assert prows == [
        ["2024-01", 0.05, 0.04],
        ["2024-02", 0.06, 0.05],
        ["2024-03", 0.07, 0.06],
    ]


def test_pivot_3col_sparse_fills_none():
    cols = ["month", "product", "rate"]
    rows = [
        ["2024-01", "CC", 0.05],  # CL missing for 2024-01
        ["2024-02", "CC", 0.06], ["2024-02", "CL", 0.05],
        ["2024-03", "CC", 0.07], ["2024-03", "CL", 0.06],
        ["2024-04", "CC", 0.07], ["2024-04", "CL", 0.06],
    ]
    pcols, prows = pivot_3col(cols, rows)
    assert pcols == ["month", "CC", "CL"]
    assert prows[0] == ["2024-01", 0.05, None]
