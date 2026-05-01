"""dictionary 页 helper 函数测试."""
from __future__ import annotations

from types import SimpleNamespace


def test_matches_query_empty_returns_true():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "") is True


def test_matches_query_by_name():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "overdue") is True


def test_matches_query_by_synonym():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "不良率") is True


def test_matches_query_no_match():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "客户") is False
