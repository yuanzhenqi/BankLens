"""kpi_bundle_view _format_value helper 测试."""
from __future__ import annotations


def test_format_value_million():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(1_500_000) == "1.50M"


def test_format_value_thousand_separator():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(12345) == "12,345"


def test_format_value_percent():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(0.1234) == "12.34%"


def test_format_value_none():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(None) == "—"


def test_format_value_integer():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(42) == "42"
