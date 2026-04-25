"""LLMClient Protocol contract."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMClient, LLMError


class _Sample(BaseModel):
    name: str
    score: float


def test_llm_client_is_protocol():
    # Protocol classes 不能直接实例化，但 issubclass-style 鸭子类型可以验
    class Fake:
        async def complete_json(self, system, user, schema, temperature=0.0):
            return schema(name="x", score=1.0)

        async def complete_text(self, system, user, temperature=0.7):
            return "ok"

    fake: LLMClient = Fake()
    assert hasattr(fake, "complete_json")
    assert hasattr(fake, "complete_text")


def test_llm_error_has_message_and_attempt():
    err = LLMError("schema validation failed", attempt=2)
    assert err.attempt == 2
    assert "schema validation failed" in str(err)
