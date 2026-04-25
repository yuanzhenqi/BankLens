"""Planner agent — 用户中文问题 → ParsedIntent."""
from __future__ import annotations

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.base import LLMClient

_SYSTEM = (
    "你是银行消金 BI 的意图解析助手。严格按 JSON schema 输出，不要返回任何额外文本。"
)


async def plan(user_query: str, llm: LLMClient) -> ParsedIntent:
    """解析中文 query 成 ParsedIntent；JSON schema 校验失败由 LLMClient 自带 retry."""
    user_prompt = render_prompt("planner", user_query=user_query)
    result = await llm.complete_json(
        system=_SYSTEM,
        user=user_prompt,
        schema=ParsedIntent,
        temperature=0.0,  # 确定性
    )
    return result  # type: ignore[return-value]
