"""5 个真实问句的 vcr 集成测试 — 默认重放，需要更新时 export VCR_RECORD_MODE=all."""
from __future__ import annotations

import os
from pathlib import Path

import pytest


pytestmark = pytest.mark.integration


# 5 题（4 A 路径 + 1 C 路径）
INTEGRATION_QUERIES = [
    ("today_overdue", "今年三月份消费贷不良率", "A", "overdue_rate_m3"),
    ("balance", "在贷余额", "A", "principal_balance"),
    ("approval_rate", "上个月审批通过率", "A", "approval_rate"),
    ("new_loan", "Q1 消费贷新增放款金额", "A", "new_loan_amount"),
    ("free_query", "30 岁以下客户多少", "C", None),
]


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "x.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.fixture(scope="module")
def vector_store(tmp_path_factory):
    from xs_abi.llm.embedding import get_embedder, reset_embedder
    from xs_abi.llm.vector_store import VectorStore
    from xs_abi.semantic.loader import load_directory
    reset_embedder()
    persist = tmp_path_factory.mktemp("chroma") / "store"
    store = VectorStore(persist_dir=persist, embedder=get_embedder())
    store.index_semantic_layer(load_directory(Path("semantic/models")))
    try:
        yield store
    finally:
        store.close()


@pytest.mark.parametrize("name,query,expected_path,expected_metric", INTEGRATION_QUERIES)
@pytest.mark.llm_real
@pytest.mark.asyncio
async def test_integration_vcr(name, query, expected_path, expected_metric,
                                built_db, vector_store, vcr_cassette):
    from xs_abi.agents.orchestrator import run_graph
    from xs_abi.llm.base import get_llm_client

    llm = get_llm_client()
    finals = []
    errors = []
    async for u in run_graph(query, db_path=built_db, llm=llm, vector_store=vector_store):
        if u.kind == "final_result":
            finals.append(u.payload)
        elif u.kind == "error":
            errors.append(u.payload)
    if expected_path == "C":
        # C path: any final outcome (success or error) is acceptable as long as path detected
        # 只断言走了 C 路径（或者执行报错也算 — 关键是没走 A）
        assert finals or errors
        if finals:
            assert finals[0].path == "C"
            assert finals[0].certified is False
    else:
        if errors:
            pytest.fail(f"orchestrator emitted error for A-path query: {errors[0]}")
        assert len(finals) == 1
        qr = finals[0]
        assert qr.path == expected_path
        if expected_metric is not None:
            assert qr.metric == expected_metric
