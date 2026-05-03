"""Phase 4j T3: build_aggrid_config 纯函数测试."""
from xs_abi.app.components.result_table import build_aggrid_config


def test_empty_rows_returns_empty_config():
    cfg = build_aggrid_config(["a", "b"], [])
    assert cfg["columnDefs"] == []
    assert cfg["rowData"] == []


def test_basic_returns_columnDefs_and_rowData():
    cfg = build_aggrid_config(["product_type", "loan_amount"], [["CC", 50000]])
    assert len(cfg["columnDefs"]) == 2
    assert cfg["rowData"] == [{"product_type": "CC", "loan_amount": 50000}]


def test_amount_col_gets_numeric_format():
    cfg = build_aggrid_config(["loan_amount"], [[50000], [100000]])
    cd = cfg["columnDefs"][0]
    assert cd["type"] == "numericColumn"
    assert "valueFormatter" in cd
    assert cd["cellClass"] == "tabular-nums"


def test_rate_col_percent_format():
    cfg = build_aggrid_config(["fpd_d7_rate"], [[0.04], [0.06]])
    cd = cfg["columnDefs"][0]
    assert "valueFormatter" in cd
    assert "100" in cd["valueFormatter"]


def test_max_min_highlight():
    cfg = build_aggrid_config(["amount"], [[100], [50], [200]])
    cd = cfg["columnDefs"][0]
    assert "cellClassRules" in cd
    assert "ag-cell-max-value" in cd["cellClassRules"]


def test_zebra_class_rules():
    cfg = build_aggrid_config(["a"], [[1]])
    assert "rowClassRules" in cfg
    assert "ag-row-zebra" in cfg["rowClassRules"]


def test_default_dom_layout():
    cfg = build_aggrid_config(["a"], [[1]])
    assert cfg["domLayout"] == "autoHeight"


def test_string_col_no_formatter():
    cfg = build_aggrid_config(["product_type"], [["CC"], ["CL"]])
    cd = cfg["columnDefs"][0]
    assert "valueFormatter" not in cd
    assert cd.get("type") != "numericColumn"
