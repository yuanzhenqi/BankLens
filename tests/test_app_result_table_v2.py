"""result_table 增强样式测试 — 5 种数据场景."""
import types
import pytest
from xs_abi.app.components.result_table import (
    _detect_col_type, _value_formatter_js, _max_min_class_rules,
)


def test_detect_col_type_rate():
    assert _detect_col_type("approval_rate", 0.85) == "rate"
    assert _detect_col_type("fpd_d7_rate", 0.04) == "rate"
    assert _detect_col_type("utilization", 0.5) == "rate"


def test_detect_col_type_amount():
    assert _detect_col_type("loan_amount", 50000) == "amount"
    assert _detect_col_type("principal_balance", 1.5e6) == "amount"


def test_detect_col_type_count():
    assert _detect_col_type("apply_count", 1234) == "count"
    assert _detect_col_type("customer_count", 100) == "count"


def test_detect_col_type_date():
    assert _detect_col_type("apply_date", "2025-01-01") == "date"
    assert _detect_col_type("disbursement_month", "2025-01") == "date"


def test_detect_col_type_string_fallback():
    assert _detect_col_type("product_type", "CL") == "string"


def test_value_formatter_rate_returns_percent():
    js = _value_formatter_js("rate")
    assert "100" in js and "toFixed" in js


def test_max_min_rules_with_3_rows():
    rules = _max_min_class_rules("amount", [[100], [50], [200]], col_idx=0)
    assert "ag-cell-max-value" in rules
    assert "200" in rules["ag-cell-max-value"]
    assert "50" in rules["ag-cell-min-value"]


def test_max_min_rules_skip_when_lt_2():
    assert _max_min_class_rules("a", [[100]], col_idx=0) == {}


def test_max_min_rules_skip_when_all_same():
    assert _max_min_class_rules("a", [[100], [100]], col_idx=0) == {}
