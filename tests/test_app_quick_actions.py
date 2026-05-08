"""quick_actions.derive_actions 单测 — 5 种 metric 场景."""
from pathlib import Path

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.app.services.quick_actions import QuickAction, derive_actions
from xs_abi.semantic.loader import load_directory


@pytest.fixture(scope="module")
def layer():
    return load_directory(Path("semantic/models"))


def test_fpd_threshold_swap(layer):
    intent = ParsedIntent(metrics=["fpd_d7_rate"], dimensions=["product_type"])
    actions = derive_actions(intent, "fpd_d7_rate", layer)
    threshold_actions = [a for a in actions if a.group == "阈值"]
    assert len(threshold_actions) == 3
    labels = {a.label for a in threshold_actions}
    assert labels == {"D1", "D7", "D30"}
    active = [a for a in threshold_actions if a.is_active]
    assert len(active) == 1 and active[0].label == "D7"


def test_fpd_threshold_swap_count_family(layer):
    intent = ParsedIntent(metrics=["fpd_d30_count"])
    actions = derive_actions(intent, "fpd_d30_count", layer)
    threshold_actions = [a for a in actions if a.group == "阈值"]
    assert {a.label for a in threshold_actions} == {"D1", "D7", "D30"}
    # 切到 D7 后 metric 应是 fpd_d7_count
    d7 = next(a for a in threshold_actions if a.label == "D7")
    assert d7.intent.metrics == ["fpd_d7_count"]


def test_overdue_5_7_segment(layer):
    intent = ParsedIntent(
        metrics=["current_overdue_count"],
        dimensions=["overdue_stage_basic"],
    )
    actions = derive_actions(intent, "current_overdue_count", layer)
    seg_actions = [a for a in actions if a.group == "分段"]
    assert {a.label for a in seg_actions} == {"5 段", "7 段"}
    active = [a for a in seg_actions if a.is_active]
    assert active[0].label == "5 段"


def test_product_type_filter_chips(layer):
    intent = ParsedIntent(metrics=["new_loan_amount"])
    actions = derive_actions(intent, "new_loan_amount", layer)
    pt_actions = [a for a in actions if a.group == "产品"]
    assert len(pt_actions) == 4
    assert {a.label for a in pt_actions} == {"全部", "CC", "CL", "AUTO"}
    # 默认"全部"是 active（无 product_type filter 时）
    active = [a for a in pt_actions if a.is_active]
    assert active[0].label == "全部"


def test_dim_swap_chips_for_metric_with_many_dims(layer):
    intent = ParsedIntent(metrics=["new_loan_amount"], dimensions=["product_type"])
    actions = derive_actions(intent, "new_loan_amount", layer)
    dim_actions = [a for a in actions if a.group == "维度"]
    assert len(dim_actions) >= 2  # 至少 channel/region 等
    labels = {a.label for a in dim_actions}
    assert "按渠道" in labels


def test_no_actions_when_metric_not_found(layer):
    intent = ParsedIntent(metrics=["does_not_exist"])
    actions = derive_actions(intent, "does_not_exist", layer)
    # 无 metric 元数据 → 没有 group=粒度/产品/维度 等
    assert all(a.group == "阈值" for a in actions) or actions == []
