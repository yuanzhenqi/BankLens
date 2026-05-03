"""Phase 4i 修复验证 (T1-T4)."""
from pathlib import Path

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.app.api import QueryResult
from xs_abi.semantic.loader import load_directory


# ============== T1: QueryResult.parsed_intent 字段 ==============

def test_query_result_has_parsed_intent_field():
    """T1: QueryResult 必须有 parsed_intent 字段."""
    r = QueryResult(
        metric="x", path="A", certified=True, columns=[], rows=[],
        sql="", chart_type="bar", duration_ms=10,
        parsed_intent={"metrics": ["x"]},
    )
    assert r.parsed_intent == {"metrics": ["x"]}


def test_query_result_parsed_intent_optional():
    """T1: parsed_intent 是 Optional，缺省 None."""
    r = QueryResult(
        metric="x", path="A", certified=True, columns=[], rows=[],
        sql="", chart_type="bar", duration_ms=10,
    )
    assert r.parsed_intent is None


# ============== T3: orchestrator grain auto-fill ==============

def test_grain_autofill_for_metric_with_default():
    """T3: granularity=None + metric 有 default_grain → 补上."""
    from xs_abi.agents.orchestrator import _patch_default_grain
    layer = load_directory(Path("semantic/models"))

    intent = ParsedIntent(metrics=["fpd_d7_rate"])
    assert intent.granularity is None
    _patch_default_grain(intent, layer)
    assert intent.granularity == "month"


def test_grain_autofill_respects_user_explicit():
    """T3: 如果用户已指定 granularity，不要覆盖."""
    from xs_abi.agents.orchestrator import _patch_default_grain
    layer = load_directory(Path("semantic/models"))

    intent = ParsedIntent(metrics=["fpd_d7_rate"], granularity="day")
    _patch_default_grain(intent, layer)
    assert intent.granularity == "day"  # 不变


def test_grain_autofill_skips_kpi_type_metric():
    """T3: KPI 类 metric（valid_grains=[]）→ 不补 granularity."""
    from xs_abi.agents.orchestrator import _patch_default_grain
    layer = load_directory(Path("semantic/models"))

    # model_active_count: valid_grains=[], default_grain=""
    intent = ParsedIntent(metrics=["model_active_count"])
    _patch_default_grain(intent, layer)
    assert intent.granularity is None
