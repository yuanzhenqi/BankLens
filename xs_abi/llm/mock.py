"""测试用 mock — LLM client + embedder."""
from __future__ import annotations

import hashlib
import struct
from typing import Any

from pydantic import BaseModel

from xs_abi.llm.base import LLMClient, LLMError


class MockLLMClient(LLMClient):
    """按顺序返回预设响应；记录所有调用便于断言.

    用法:
        mock = MockLLMClient(json_responses=[ParsedIntent(...), LinkedMetric(...)])
        result = await mock.complete_json(...)  # 返第一个
    """

    def __init__(
        self,
        json_responses: list[BaseModel] | None = None,
        text_responses: list[str] | None = None,
    ) -> None:
        self._json_queue = list(json_responses or [])
        self._text_queue = list(text_responses or [])
        self.calls: list[dict[str, Any]] = []

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        self.calls.append({
            "kind": "json", "system": system, "user": user,
            "schema": schema.__name__, "temperature": temperature,
        })
        if not self._json_queue:
            raise LLMError("MockLLMClient.json_responses exhausted", attempt=0)
        return self._json_queue.pop(0)

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        self.calls.append({
            "kind": "text", "system": system, "user": user, "temperature": temperature,
        })
        if not self._text_queue:
            raise LLMError("MockLLMClient.text_responses exhausted", attempt=0)
        return self._text_queue.pop(0)


class MockEmbedder:
    """用 SHA-256 hash 派生确定性向量；同输入永远同向量，不同输入向量不同."""

    def __init__(self, dim: int = 1024) -> None:
        self._dim = dim

    def embed(self, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # 把 hash 切成 4-byte float，循环用满 dim
        floats: list[float] = []
        i = 0
        while len(floats) < self._dim:
            chunk = h[i % len(h):(i % len(h)) + 4]
            if len(chunk) < 4:
                chunk = chunk + b"\x00" * (4 - len(chunk))
            (val,) = struct.unpack("<I", chunk)
            floats.append((val % 10000) / 10000.0)
            i += 4
        return floats[: self._dim]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]
