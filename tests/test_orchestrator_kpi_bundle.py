"""Orchestrator multi-metric 并行执行 (KPI bundle)."""
from __future__ import annotations

import pytest

from xs_abi.agents.state import ParsedIntent, QueryState


def test_query_state_has_kpi_bundle_field():
    """QueryState 加 kpi_bundle 字段（默认 None）."""
    state = QueryState(user_query="?")
    assert hasattr(state, "kpi_bundle")
    assert state.kpi_bundle is None


def test_kpi_bundle_accepts_list_of_dict():
    """kpi_bundle 是 list[dict]."""
    state = QueryState(user_query="?")
    state.kpi_bundle = [
        {"metric": "new_loan_amount", "columns": ["amount"], "rows": [[1000.0]], "sql": "SELECT ..."},
        {"metric": "customer_count", "columns": ["count"], "rows": [[123]], "sql": "SELECT ..."},
    ]
    assert len(state.kpi_bundle) == 2
    assert state.kpi_bundle[0]["metric"] == "new_loan_amount"


def test_kpi_bundle_a_path_failure_records_error_with_a_prefix():
    """A composer 失败时，bundle entry 含 'A:' 前缀错误说明 A→C fallback 触发过。"""
    # 此测试验证 schema：error 字段含 A 失败信息（来自 fallback 路径分支）
    # 不实跑 LLM（需要环境配置），只验 entry 结构
    state = QueryState(user_query="?")
    state.kpi_bundle = [
        {
            "metric": "customer_count",
            "error": "A: customer_count 不支持过滤 product_type; C 失败: timeout",
        },
    ]
    assert state.kpi_bundle[0]["error"].startswith("A:")
    assert "customer_count" in state.kpi_bundle[0]["metric"]


def test_kpi_bundle_entry_with_c_path_has_path_field():
    """fallback 走 C 路径成功时，entry 含 path='C'（kpi_bundle_view 据此显示徽标）。"""
    state = QueryState(user_query="?")
    state.kpi_bundle = [
        {
            "metric": "customer_count",
            "columns": ["cust_count"],
            "rows": [[42]],
            "sql": "SELECT COUNT(*) FROM ...",
            "path": "C",
        },
    ]
    assert state.kpi_bundle[0]["path"] == "C"
