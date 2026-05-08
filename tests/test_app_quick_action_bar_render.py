"""quick_action_bar 渲染测试 — 组件可调用性 + derive_actions 覆盖."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.app.components.quick_action_bar import quick_action_bar
from xs_abi.app.services.quick_actions import QuickAction, derive_actions
from xs_abi.semantic.loader import load_directory


def test_derive_actions_for_fpd_d7_rate_layout():
    """检测 fpd_d7_rate × product_type 派生的 group 完整性."""
    layer = load_directory(Path("semantic/models"))
    intent = ParsedIntent(metrics=["fpd_d7_rate"], dimensions=["product_type"])
    actions = derive_actions(intent, "fpd_d7_rate", layer)
    groups = {a.group for a in actions}
    assert "阈值" in groups
    assert any(g in groups for g in ("产品", "维度", "粒度"))


def test_quick_action_bar_callable():
    assert callable(quick_action_bar)


def test_derive_actions_returns_list():
    """derive_actions 无 layer 时返回空列表，不抛异常."""
    intent = ParsedIntent(metrics=["fpd_d1_rate"])
    actions = derive_actions(intent, "fpd_d1_rate", None)
    assert isinstance(actions, list)


def test_derive_actions_active_flag():
    """当前 metric 的 action 应该 is_active=True."""
    layer = load_directory(Path("semantic/models"))
    intent = ParsedIntent(metrics=["fpd_d7_rate"])
    actions = derive_actions(intent, "fpd_d7_rate", layer)
    threshold_actions = [a for a in actions if a.group == "阈值"]
    active = [a for a in threshold_actions if a.is_active]
    assert len(active) == 1
    assert active[0].label == "D7"
