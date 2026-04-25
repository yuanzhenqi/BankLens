"""OpenAI 兼容协议客户端 — JSON mode + Pydantic schema retry."""
from __future__ import annotations

import json
import logging
import re

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from xs_abi.llm.base import LLMClient, LLMError

logger = logging.getLogger(__name__)

# 部分模型（Qwen 等）即使 JSON mode 也会包 markdown 代码块，先剥掉再 parse
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _strip_json_fences(content: str) -> str:
    m = _FENCE_RE.match(content)
    return m.group(1).strip() if m else content


class OpenAICompatClient(LLMClient):
    """适配 DeepSeek / Kimi / OpenAI / 内部网关等任何兼容 v1/chat/completions 协议."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self._model = model
        self._max_retries = max_retries

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        last_error: str | None = None
        prompt_user = user
        for attempt in range(self._max_retries):
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt_user},
                ],
                response_format={"type": "json_object"},
                temperature=temperature,
            )
            raw = response.choices[0].message.content or ""
            content = _strip_json_fences(raw)
            try:
                return schema.model_validate_json(content)
            except ValidationError as e:
                last_error = str(e)
                logger.warning(
                    "LLM JSON schema validation failed (attempt %d): %s", attempt + 1, e
                )
                # 把错误回灌给 LLM，让它自己改正
                prompt_user = (
                    f"{user}\n\n上次返回 `{content}` 不符合 schema，错误: {last_error}\n"
                    f"请严格按 schema 重新生成 JSON."
                )
            except json.JSONDecodeError as e:
                last_error = f"non-JSON content: {content[:200]}"
                logger.warning("LLM returned non-JSON (attempt %d): %s", attempt + 1, e)
                prompt_user = (
                    f"{user}\n\n上次返回不是合法 JSON: `{content[:200]}`\n请只返回 JSON."
                )
        raise LLMError(f"schema validation failed after {self._max_retries} attempts: {last_error}",
                       attempt=self._max_retries)

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
        )
        return response.choices[0].message.content or ""
