"""Refiner agent — Validator 失败后单轮 LLM 重写."""
from __future__ import annotations

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.base import LLMClient


class _RefinerResponse(BaseModel):
    sql: str
    rationale: str


async def refine(
    bad_sql: str,
    error: str,
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """拿 Validator 错误信息 + 上次坏 SQL 让 LLM 重写一次。返 (new_sql, rationale)."""
    user_prompt = render_prompt(
        "refiner",
        user_query=user_query,
        parsed_intent_json=intent.model_dump_json(),
        bad_sql=bad_sql,
        error=error,
    )
    resp = await llm.complete_json(
        system="你是 SQL 修正助手。严格按 JSON 返回 {sql, rationale}。",
        user=user_prompt,
        schema=_RefinerResponse,
        temperature=0.0,
    )
    return resp.sql.strip(), f"Refiner · {resp.rationale}"
