"""Planner agent — 用户中文问题 → ParsedIntent."""
from __future__ import annotations

import json

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.base import LLMClient

_SYSTEM = (
    "你是银行消金 BI 的意图解析助手。严格按 JSON schema 输出，不要返回任何额外文本。"
)


async def plan(
    user_query: str,
    llm: LLMClient,
    previous_intent: ParsedIntent | None = None,
) -> ParsedIntent:
    """解析中文 query 成 ParsedIntent；JSON schema 校验失败由 LLMClient 自带 retry.

    previous_intent: 上一次查询的意图（用于 multi-turn 差量调整）。
    """
    previous_intent_json = (
        json.dumps(previous_intent.model_dump(), ensure_ascii=False, default=str)
        if previous_intent is not None
        else "null"
    )
    user_prompt = render_prompt(
        "planner",
        user_query=user_query,
        previous_intent_json=previous_intent_json,
    )
    result = await llm.complete_json(
        system=_SYSTEM,
        user=user_prompt,
        schema=ParsedIntent,
        temperature=0.0,  # 确定性
    )
    return result  # type: ignore[return-value]
