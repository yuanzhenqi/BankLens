"""vintage_view 单测 — 仅验 helper，UI 渲染冒烟（不验视觉）."""
from __future__ import annotations

import pytest


def test_format_amount_million():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(1_500_000) == "¥1.5M"


def test_format_amount_thousand():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(1500) == "¥1.5K"


def test_format_amount_small():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(500) == "¥500"


def test_format_amount_none():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(None) == "—"
