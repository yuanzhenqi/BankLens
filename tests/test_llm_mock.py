"""MockLLMClient — 按顺序返回预设响应."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMError
from xs_abi.llm.mock import MockEmbedder, MockLLMClient


class _Sample(BaseModel):
    metric: str
    confidence: float


@pytest.mark.asyncio
async def test_mock_returns_responses_in_order():
    client = MockLLMClient(json_responses=[
        _Sample(metric="m1", confidence=0.9),
        _Sample(metric="m2", confidence=0.5),
    ])
    r1 = await client.complete_json("sys", "user1", _Sample)
    r2 = await client.complete_json("sys", "user2", _Sample)
    assert r1.metric == "m1"
    assert r2.metric == "m2"


@pytest.mark.asyncio
async def test_mock_text_responses():
    client = MockLLMClient(text_responses=["hi", "bye"])
    assert await client.complete_text("s", "u") == "hi"
    assert await client.complete_text("s", "u") == "bye"


@pytest.mark.asyncio
async def test_mock_raises_when_exhausted():
    client = MockLLMClient(json_responses=[_Sample(metric="m", confidence=0.5)])
    await client.complete_json("s", "u", _Sample)
    with pytest.raises(LLMError):
        await client.complete_json("s", "u", _Sample)


@pytest.mark.asyncio
async def test_mock_records_calls():
    client = MockLLMClient(json_responses=[_Sample(metric="m", confidence=0.5)])
    await client.complete_json("sys-prompt", "user-prompt", _Sample, temperature=0.2)
    assert len(client.calls) == 1
    assert client.calls[0]["system"] == "sys-prompt"
    assert client.calls[0]["user"] == "user-prompt"
    assert client.calls[0]["temperature"] == 0.2


def test_mock_embedder_returns_deterministic_vectors():
    embedder = MockEmbedder(dim=8)
    v1 = embedder.embed("消费贷")
    v2 = embedder.embed("消费贷")
    v3 = embedder.embed("信用卡")
    assert len(v1) == 8
    assert v1 == v2
    assert v1 != v3
