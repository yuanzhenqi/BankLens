from __future__ import annotations

from xs_abi.app.api import AgentStep, QueryResult
from xs_abi.app.state import AppState


def test_initial_state_is_empty():
    s = AppState()
    assert s.current_query == ""
    assert s.history == []
    assert s.agent_steps == []
    assert s.result is None
    assert s.is_loading is False


def test_set_query_starts_loading():
    s = AppState()
    s.start_query("消费贷 M3+")
    assert s.current_query == "消费贷 M3+"
    assert s.is_loading is True
    assert s.agent_steps == []
    assert s.result is None


def test_append_agent_step():
    s = AppState()
    s.start_query("x")
    step = AgentStep("Planner", 100, "success", "ok")
    s.append_agent_step(step)
    assert len(s.agent_steps) == 1
    assert s.agent_steps[0].name == "Planner"


def test_finish_query_clears_loading_and_appends_history():
    s = AppState()
    s.start_query("x")
    s.append_agent_step(AgentStep("a", 1, "success", "ok"))
    result = QueryResult(
        metric="m", path="A", certified=True,
        columns=["c"], rows=[[1]], sql="...", chart_type="kpi", duration_ms=100,
    )
    s.finish_query(result)
    assert s.is_loading is False
    assert s.result == result
    assert s.history[-1] == "x"


def test_history_capped_at_5():
    s = AppState()
    for i in range(7):
        s.start_query(f"q{i}")
        s.finish_query(QueryResult(
            metric="m", path="A", certified=True,
            columns=[], rows=[], sql="", chart_type="kpi", duration_ms=0,
        ))
    assert len(s.history) == 5
    assert "q6" in s.history
    assert "q0" not in s.history


def test_app_state_error_message_default_none():
    from xs_abi.app.state import AppState
    s = AppState()
    assert s.error_message is None


def test_fail_query_sets_error_message():
    from xs_abi.app.state import AppState
    s = AppState()
    s.is_loading = True
    s.fail_query("LLM 超时")
    assert s.is_loading is False
    assert s.error_message == "LLM 超时"


def test_start_query_clears_error_message():
    from xs_abi.app.state import AppState
    s = AppState()
    s.error_message = "上次失败了"
    s.start_query("新问题")
    assert s.error_message is None
