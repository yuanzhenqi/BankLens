"""Refiner agent — 单轮 LLM 重写."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.agents.refiner import refine
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


class _RefinerResp(BaseModel):
    sql: str
    rationale: str


@pytest.mark.asyncio
async def test_refine_returns_new_sql_and_rationale():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot",
                    rationale="改用白名单表"),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    sql, rationale = await refine(
        bad_sql="SELECT * FROM users_secret",
        error="tables not allowed: ['users_secret']",
        intent=intent,
        user_query="客户数",
        llm=mock,
    )
    assert "dws_loan_daily_snapshot" in sql
    assert "Refiner" in rationale
    assert "改用白名单表" in rationale


@pytest.mark.asyncio
async def test_refine_prompt_contains_all_context():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT 1", rationale="ok"),
    ])
    intent = ParsedIntent(metrics=["foo"])
    await refine(
        bad_sql="DROP TABLE x",
        error="top-level must be SELECT, got Drop",
        intent=intent,
        user_query="原始问题",
        llm=mock,
    )
    user_prompt = mock.calls[0]["user"]
    assert "原始问题" in user_prompt
    assert "DROP TABLE x" in user_prompt
    assert "top-level must be SELECT" in user_prompt
    assert "foo" in user_prompt  # parsed_intent_json 含 metric


@pytest.mark.asyncio
async def test_refine_strips_sql_whitespace():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="  \n  SELECT 1  \n  ", rationale="trim"),
    ])
    sql, _ = await refine(
        bad_sql="x", error="y",
        intent=ParsedIntent(metrics=["m"]),
        user_query="q", llm=mock,
    )
    assert sql == "SELECT 1"


@pytest.mark.asyncio
async def test_refine_temperature_is_zero():
    """Refiner 用 temperature=0 保证确定性（同 Composer C 一致）."""
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT 1", rationale="ok"),
    ])
    await refine(
        bad_sql="x", error="y",
        intent=ParsedIntent(metrics=["m"]),
        user_query="q", llm=mock,
    )
    assert mock.calls[0]["temperature"] == 0.0
