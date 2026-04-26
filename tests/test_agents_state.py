"""QueryState 与三个核心 schema."""
from __future__ import annotations

from xs_abi.agents.state import (
    AgentStep,
    LinkedMetric,
    ParsedIntent,
    QueryState,
)


def test_parsed_intent_defaults():
    intent = ParsedIntent(metrics=["overdue_rate_m3"])
    assert intent.dimensions == []
    assert intent.filters == {}
    assert intent.time_range is None
    assert intent.granularity is None


def test_linked_metric_required_fields():
    lm = LinkedMetric(
        name="overdue_rate_m3", confidence=0.9,
        matched_synonym="不良率", reason="语义相似",
    )
    assert lm.name == "overdue_rate_m3"
    assert lm.confidence == 0.9


def test_query_state_starts_empty():
    state = QueryState(user_query="今年三月不良率")
    assert state.parsed_intent is None
    assert state.linked_metrics == []
    assert state.sql_path is None
    assert state.generated_sql is None
    assert state.columns == []
    assert state.rows == []
    assert state.execution_error is None
    assert state.chart_type is None
    assert state.chart_option is None
    assert state.agent_trace == []
    assert state.refine_count == 0


def test_agent_step_serializes():
    step = AgentStep(name="Planner", duration_ms=120, status="success", summary="ok")
    d = step.model_dump()
    assert d["name"] == "Planner"
    assert d["detail"] == {}


def test_query_state_validator_fields_default_none():
    from xs_abi.agents.state import QueryState
    s = QueryState(user_query="x")
    assert s.validator_passed is None
    assert s.validation_error is None
