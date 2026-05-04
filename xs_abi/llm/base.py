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
    """从 settings + env 构造默认实例（OpenAI 兼容协议）.

    优先级：data/settings.json > env > 硬编码默认.
    若 api_key 最终仍为空，抛 RuntimeError；测试请用 monkeypatch 替换本函数.
    """
    # 优先从 settings 读
    try:
        from xs_abi.app.services.settings_store import get_settings
        s = get_settings().llm
        api_key = s.api_key or os.environ.get("LLM_API_KEY", "")
        base_url = s.base_url
        model = s.model
        timeout = float(s.timeout)
        max_retries = int(s.max_retries)
    except Exception:  # noqa: BLE001
        # 设置中心不可用 → 退回 env
        api_key = os.environ.get("LLM_API_KEY", "")
        base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
        model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
        timeout = float(os.environ.get("LLM_TIMEOUT", "30"))
        max_retries = int(os.environ.get("LLM_MAX_RETRIES", "2"))

    if not api_key:
        raise RuntimeError(
            "LLM_API_KEY not set. 在 .env 配置或在 /settings 设置."
        )
    from xs_abi.llm.openai_compat import OpenAICompatClient

    return OpenAICompatClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout=timeout,
        max_retries=max_retries,
    )
