"""Orchestrator — LangGraph 状态机 + 流式 events."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from xs_abi.agents.orchestrator import build_graph, run_graph
from xs_abi.agents.state import LinkedMetric, ParsedIntent, QueryState
from xs_abi.app.api import StateUpdate
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture
def store(tmp_path: Path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    try:
        yield s
    finally:
        s.close()


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    """完整跑一次 build 拿到能 query 的 DB（与 test_app_api 同款）."""
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.mark.asyncio
async def test_run_graph_path_a_emits_seven_steps(store, built_db):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.92, matched_synonym="余额", reason=""),
    ])
    updates: list[StateUpdate] = []
    async for u in run_graph("在贷余额", db_path=built_db, llm=mock, vector_store=store):
        updates.append(u)
    started = [u for u in updates if u.kind == "agent_started"]
    completed = [u for u in updates if u.kind == "agent_completed"]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "A"
    assert len(started) == len(completed) >= 5  # 7 步 Phase 2 兼容


@pytest.mark.asyncio
async def test_run_graph_path_c_when_low_confidence(store, built_db):
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户老王"]),
        _Rerank(selected=None, confidence=0.2, reason="PII 无法映射"),
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot", rationale="未治理"),
    ])
    updates = []
    async for u in run_graph("客户老王的贷款情况", db_path=built_db, llm=mock, vector_store=store):
        updates.append(u)
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "C"
    assert finals[0].payload.certified is False


@pytest.mark.asyncio
async def test_run_graph_emits_error_on_executor_failure(store, built_db):
    """Executor 阶段失败：SQL 通过 Validator，但 DuckDB 跑时报错（如除零）."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["未知"]),
        _Rerank(selected=None, confidence=0.1, reason="?"),
        # SQL 过 Validator (合法 SELECT、白名单表、无外部 fn、EXPLAIN ok)
        # 但运行时报错（DuckDB EXPLAIN 不抓类型转换错误；执行时报）
        _CResp(sql="SELECT 'abc'::INTEGER AS x FROM dws_loan_daily_snapshot LIMIT 1",
              rationale="bad"),
    ])
    error_updates = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
    assert len(error_updates) >= 1


def test_build_graph_returns_compiled_graph(store):
    mock = MockLLMClient()
    graph = build_graph(llm=mock, vector_store=store, db_path=Path("/tmp/x"))
    # LangGraph compiled graph 至少有 invoke / astream 方法
    assert hasattr(graph, "ainvoke") or hasattr(graph, "astream")


# ===== Phase 4a: A → C 降级 =====

@pytest.mark.asyncio
async def test_run_graph_unsupported_dim_falls_back_to_c(store, built_db):
    """A 路径 metric 命中但维度不支持 → 降级到 C 路径调 LLM."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["不良率"], dimensions=["age_group"]),
        _Rerank(selected="overdue_rate_m3", confidence=0.92,
               matched_synonym="不良率", reason=""),
        _CResp(sql="SELECT 1", rationale="不支持的维度，LLM 兜底"),
    ])
    finals = []
    async for u in run_graph("不良率按年龄段拆", db_path=built_db, llm=mock,
                              vector_store=store):
        if u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "C"  # 降级了
    assert finals[0].certified is False


@pytest.mark.asyncio
async def test_run_graph_unknown_metric_still_fatal(store, built_db):
    """linked.name 不在 COMPOSERS（治理库都没有）→ KeyError → execution_error."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["新建指标"]),
        _Rerank(selected="not_in_composers", confidence=0.9,
               matched_synonym="新建指标", reason=""),
    ])
    error_updates = []
    async for u in run_graph("新建指标", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
    assert len(error_updates) >= 1


# ===== Phase 4b: Validator + Refiner =====

@pytest.mark.asyncio
async def test_run_graph_a_path_skips_validator(store, built_db):
    """A 路径不过 Validator —— 用治理指标 + 合法维度，应直走 Composer → Executor."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.92,
               matched_synonym="余额", reason=""),
    ])
    finals = []
    agents_seen = set()
    async for u in run_graph("在贷余额", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.add(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "A"
    assert "Validator" not in agents_seen  # A 路径完全绕过


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_passes_no_refiner(store, built_db):
    """C 路径 Validator 一次过，不触发 Refiner."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot",
              rationale="未治理"),
    ])
    finals = []
    agents_seen = []
    async for u in run_graph("客户数", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.append(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "C"
    assert "Validator" in agents_seen
    assert "Refiner" not in agents_seen


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_fails_refiner_fixes(store, built_db):
    """C 路径首次 SQL 过不了 Validator，Refiner 给个合法 SQL，Validator 第二次过."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        # 第 1 次 LLM 返个有禁用函数的 SQL（被 Validator 拒）
        _CResp(sql="SELECT * FROM read_csv('/tmp/leak.csv')", rationale="bad"),
        # Refiner 第 2 次 LLM 返合法 SQL
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot", rationale="改用白名单表"),
    ])
    finals = []
    agents_seen = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.append(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    # Validator 出现 2 次（首次失败 + Refiner 后再过）
    assert agents_seen.count("Validator") == 2
    assert "Refiner" in agents_seen
    assert len(finals) == 1
    assert finals[0].path == "C"


@pytest.mark.asyncio
async def test_run_graph_c_path_refiner_also_fails_emits_error(store, built_db):
    """Refiner 重写后仍过不了 Validator → END(error)."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="DROP TABLE x", rationale="bad"),
        _CResp(sql="DROP TABLE y", rationale="还是 bad"),
    ])
    error_updates = []
    finals = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(error_updates) >= 1
    assert len(finals) == 0
    assert "Validator" in str(error_updates[0]) or "rejected" in str(error_updates[0])


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_injects_limit(store, built_db):
    """Composer C 输出无 LIMIT 的 SQL，Validator 应注入 LIMIT 10000，Executor 跑的是改写后版本."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="SELECT loan_id FROM dws_loan_daily_snapshot",
              rationale="无 LIMIT"),
    ])
    finals = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    qr = finals[0]
    assert "LIMIT" in qr.sql.upper()
    assert "10000" in qr.sql
    assert len(qr.rows) <= 10000
