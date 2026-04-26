"""Entity Linker — embedding 召回 + LLM 重排."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from xs_abi.agents.entity_linker import link_entities
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _RerankResp(BaseModel):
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


@pytest.mark.asyncio
async def test_link_entities_high_confidence_returns_path_a(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="overdue_rate_m3", confidence=0.92,
                   matched_synonym="不良率", reason="语义同义"),
    ])
    intent = ParsedIntent(metrics=["不良率"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"
    assert len(linked) == 1
    assert linked[0].name == "overdue_rate_m3"
    assert linked[0].confidence == 0.92


@pytest.mark.asyncio
async def test_link_entities_low_confidence_returns_path_c(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected=None, confidence=0.3, matched_synonym="", reason="未知"),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "C"
    assert linked == []


@pytest.mark.asyncio
async def test_link_entities_threshold_boundary_at_0_7(store):
    """confidence == 0.7 走 A；< 0.7 走 C."""
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="approval_rate", confidence=0.7,
                   matched_synonym="过件率", reason="近义"),
    ])
    intent = ParsedIntent(metrics=["过件率"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"


@pytest.mark.asyncio
async def test_link_entities_multiple_metrics(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="overdue_rate_m3", confidence=0.9,
                   matched_synonym="不良率", reason=""),
        _RerankResp(selected="new_loan_amount", confidence=0.85,
                   matched_synonym="放款额", reason=""),
    ])
    intent = ParsedIntent(metrics=["不良率", "放款额"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"
    assert len(linked) == 2
    assert {l.name for l in linked} == {"overdue_rate_m3", "new_loan_amount"}


@pytest.mark.asyncio
async def test_link_entities_empty_intent_returns_path_c(store, mock_llm):
    intent = ParsedIntent(metrics=[])
    linked, path = await link_entities(intent, store, mock_llm)
    assert path == "C"
    assert linked == []
