from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from xs_abi.app.api import (
    StateUpdate,
    QueryResult,
    AgentStep,
    run_query,
    get_metric_tree,
)


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    """造一份 DuckDB 给 api 测试用."""
    from xs_abi.data.build import build
    out = tmp_path_factory.mktemp("api") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


@pytest.mark.asyncio
async def test_run_query_m3_trend_yields_agent_steps(built_db):
    """问 M3+ 趋势应得到 7 步 agent + 一个 final result."""
    updates: list[StateUpdate] = []
    async for update in run_query("消费贷 M3+ 趋势", db_path=built_db):
        updates.append(update)
    # 至少 7 步 agent + 1 final
    agent_kinds = [u.kind for u in updates if u.kind == "agent_completed"]
    assert len(agent_kinds) == 7
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    result: QueryResult = finals[0].payload
    assert result.metric == "overdue_rate_m3"
    assert result.path == "A"
    assert len(result.rows) > 0
    assert len(result.columns) >= 2


@pytest.mark.asyncio
async def test_run_query_principal_balance(built_db):
    """问在贷余额."""
    updates = [u async for u in run_query("看一下在贷余额", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.metric == "principal_balance"


@pytest.mark.asyncio
async def test_run_query_unknown_pattern_returns_fallback(built_db):
    """匹配不到模板的 query 应返回带 path='C' 的兜底结果."""
    updates = [u async for u in run_query("一些奇怪的问题", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "C"


def test_get_metric_tree_returns_domains():
    """语义层指标树读取."""
    tree = get_metric_tree()
    assert isinstance(tree, list)
    assert len(tree) >= 1
    domain = tree[0]
    assert "domain" in domain
    assert "metrics" in domain
    assert isinstance(domain["metrics"], list)


def test_agent_step_dataclass_fields():
    """AgentStep 必须有 name/duration_ms/status 字段."""
    step = AgentStep(name="Planner", duration_ms=120, status="success", summary="x")
    assert step.name == "Planner"
    assert step.duration_ms == 120
    assert step.status == "success"


@pytest.mark.asyncio
async def test_run_query_emits_error_on_db_failure(tmp_path):
    """不存在的 DuckDB 文件应产生 error StateUpdate 而非 unhandled exception."""
    bad_db = tmp_path / "nonexistent.duckdb"
    updates = [u async for u in run_query("M3+ 逾期率", db_path=bad_db)]
    error_updates = [u for u in updates if u.kind == "error"]
    assert len(error_updates) == 1
    failed_steps = [
        u for u in updates
        if u.kind == "agent_completed"
        and u.payload.name == "Executor"
        and u.payload.status == "failed"
    ]
    assert len(failed_steps) == 1


@pytest.mark.asyncio
async def test_run_query_path_a_for_certified(built_db):
    """通过率 query 应得到 path='A'."""
    updates = [u async for u in run_query("审批通过率", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "A"
    assert finals[0].payload.certified is True
    assert finals[0].payload.metric == "approval_rate"


@pytest.mark.asyncio
async def test_run_query_emits_exactly_seven_agents(built_db):
    """应严格 7 步 agent_completed (Planner ... Viz Picker)."""
    updates = [u async for u in run_query("消费贷 M3+ 趋势", db_path=built_db)]
    agent_completed = [u for u in updates if u.kind == "agent_completed"]
    assert len(agent_completed) == 7
    expected = ["Planner", "Entity Linker", "Value Linker",
                "SQL Composer", "Validator", "Executor", "Viz Picker"]
    actual = [u.payload.name for u in agent_completed]
    assert actual == expected
