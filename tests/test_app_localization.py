"""Phase 4k T2: 汉化测试 — column_labels + metric_label 注入与渲染."""
from pathlib import Path

import pytest

from xs_abi.app.components.result_table import build_aggrid_config
from xs_abi.semantic.loader import load_directory


@pytest.fixture(scope="module")
def layer():
    return load_directory(Path("semantic/models"))


def test_build_aggrid_config_uses_column_labels():
    """传 column_labels 时 headerName 用 label."""
    cfg = build_aggrid_config(
        ["fpd_d7_rate", "month"],
        [[0.04, "2025-01"]],
        column_labels={"fpd_d7_rate": "D7+ 首逾率", "month": "月份"},
    )
    headers = [c["headerName"] for c in cfg["columnDefs"]]
    assert "D7+ 首逾率" in headers
    assert "月份" in headers


def test_build_aggrid_config_no_labels_falls_back():
    """无 column_labels → headerName 退化为原 column name."""
    cfg = build_aggrid_config(["fpd_d7_rate"], [[0.04]])
    assert cfg["columnDefs"][0]["headerName"] == "fpd_d7_rate"


def test_build_column_labels_helper(layer):
    """orchestrator helper 能从 layer 拿 metric.label."""
    from xs_abi.agents.orchestrator import _build_column_labels
    from xs_abi.agents.state import ParsedIntent

    intent = ParsedIntent(metrics=["fpd_d7_rate"], dimensions=["product_type"])
    labels, metric_label = _build_column_labels(
        intent, ["month", "product_type", "fpd_d7_rate"], layer,
    )
    assert metric_label == "D7+ 首逾率"
    assert labels["fpd_d7_rate"] == "D7+ 首逾率"
    assert labels["product_type"] == "产品类型"
    assert labels["month"] == "月份"


def test_build_column_labels_no_intent(layer):
    """intent=None 时 metric_label=None，column_labels 仍正常填 dimension/grain."""
    from xs_abi.agents.orchestrator import _build_column_labels

    labels, metric_label = _build_column_labels(None, ["month", "product_type"], layer)
    assert metric_label is None
    assert labels["month"] == "月份"
    assert labels["product_type"] == "产品类型"


def test_build_column_labels_no_layer():
    """layer=None → 返回空 dict + None，不抛异常."""
    from xs_abi.agents.orchestrator import _build_column_labels
    from xs_abi.agents.state import ParsedIntent

    intent = ParsedIntent(metrics=["fpd_d7_rate"])
    labels, metric_label = _build_column_labels(intent, ["fpd_d7_rate"], None)
    assert labels == {}
    assert metric_label is None


def test_build_column_labels_empty_columns(layer):
    """columns=[] → 返回空 dict，不抛异常."""
    from xs_abi.agents.orchestrator import _build_column_labels
    from xs_abi.agents.state import ParsedIntent

    intent = ParsedIntent(metrics=["fpd_d7_rate"])
    labels, metric_label = _build_column_labels(intent, [], layer)
    assert labels == {}
    assert metric_label == "D7+ 首逾率"


def test_query_result_has_column_labels_and_metric_label_fields():
    from xs_abi.app.api import QueryResult
    r = QueryResult(
        metric="x", path="A", certified=True, columns=[], rows=[],
        sql="", chart_type="bar", duration_ms=10,
        column_labels={"x": "测试"},
        metric_label="主指标",
    )
    assert r.column_labels == {"x": "测试"}
    assert r.metric_label == "主指标"


def test_query_result_defaults_to_none():
    """QueryResult 默认 column_labels=None, metric_label=None（向后兼容）."""
    from xs_abi.app.api import QueryResult
    r = QueryResult(
        metric="x", path="A", certified=True, columns=[], rows=[],
        sql="", chart_type="bar", duration_ms=10,
    )
    assert r.column_labels is None
    assert r.metric_label is None
