"""OpenAICompatClient — JSON mode + schema retry."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMError
from xs_abi.llm.openai_compat import OpenAICompatClient


class _Schema(BaseModel):
    metric: str
    confidence: float


@pytest.fixture
def client():
    return OpenAICompatClient(
        base_url="https://fake/v1",
        api_key="sk-test",
        model="fake-model",
        timeout=5.0,
        max_retries=2,
    )


@pytest.mark.asyncio
async def test_complete_json_success_first_try(client):
    fake_response = AsyncMock()
    fake_response.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1","confidence":0.9}'))]
    with patch.object(client._client.chat.completions, "create", AsyncMock(return_value=fake_response)):
        result = await client.complete_json("sys", "user", _Schema)
    assert isinstance(result, _Schema)
    assert result.metric == "m1"
    assert result.confidence == 0.9


@pytest.mark.asyncio
async def test_complete_json_retries_on_bad_schema(client):
    bad = AsyncMock()
    bad.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1"}'))]  # 缺 confidence
    good = AsyncMock()
    good.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1","confidence":0.5}'))]
    with patch.object(
        client._client.chat.completions,
        "create",
        AsyncMock(side_effect=[bad, good]),
    ) as mock_create:
        result = await client.complete_json("sys", "user", _Schema)
    assert result.confidence == 0.5
    assert mock_create.call_count == 2


@pytest.mark.asyncio
async def test_complete_json_raises_after_max_retries(client):
    bad = AsyncMock()
    bad.choices = [AsyncMock(message=AsyncMock(content="not json at all"))]
    with patch.object(
        client._client.chat.completions,
        "create",
        AsyncMock(return_value=bad),
    ):
        with pytest.raises(LLMError) as exc:
            await client.complete_json("sys", "user", _Schema)
    assert exc.value.attempt >= 2


@pytest.mark.asyncio
async def test_complete_json_strips_markdown_fences(client):
    """部分模型（Qwen 等）即使 JSON mode 也会包 ```json\\n...\\n``` 代码块."""
    wrapped = AsyncMock()
    wrapped.choices = [AsyncMock(message=AsyncMock(
        content='```json\n{"metric":"m1","confidence":0.7}\n```'
    ))]
    with patch.object(client._client.chat.completions, "create",
                      AsyncMock(return_value=wrapped)):
        result = await client.complete_json("sys", "user", _Schema)
    assert result.metric == "m1"
    assert result.confidence == 0.7


@pytest.mark.asyncio
async def test_complete_text_returns_string(client):
    fake = AsyncMock()
    fake.choices = [AsyncMock(message=AsyncMock(content="hello"))]
    with patch.object(client._client.chat.completions, "create", AsyncMock(return_value=fake)):
        result = await client.complete_text("sys", "user")
    assert result == "hello"
