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
