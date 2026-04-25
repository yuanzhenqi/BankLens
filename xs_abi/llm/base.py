"""LLMClient Protocol + factory + error types."""
from __future__ import annotations

import os
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """LLM 调用失败（网络 / schema / 超时等）."""

    def __init__(self, message: str, attempt: int = 0) -> None:
        super().__init__(message)
        self.attempt = attempt


@runtime_checkable
class LLMClient(Protocol):
    """LLM 客户端协议 — JSON mode 与自由文本两条路径."""

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        """以 JSON mode 返回 Pydantic schema 实例（失败抛 LLMError）."""
        ...

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        """返回自由文本（少量场景用，例如 viz 兜底）."""
        ...


def get_llm_client() -> LLMClient:
    """从环境变量构造默认实例（OpenAI 兼容协议）.

    若 LLM_API_KEY 未设置抛 RuntimeError；测试请用 monkeypatch 替换本函数.
    """
    if not os.environ.get("LLM_API_KEY"):
        raise RuntimeError(
            "LLM_API_KEY not set. 在 .env 配置或测试用 monkeypatch 替换 get_llm_client()."
        )
    from xs_abi.llm.openai_compat import OpenAICompatClient

    return OpenAICompatClient(
        base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.environ["LLM_API_KEY"],
        model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        timeout=float(os.environ.get("LLM_TIMEOUT", "30")),
        max_retries=int(os.environ.get("LLM_MAX_RETRIES", "2")),
    )
