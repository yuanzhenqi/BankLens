"""planner.plan with previous_intent — multi-turn 支持."""
from __future__ import annotations

import pytest

from xs_abi.agents.planner import plan
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


@pytest.mark.asyncio
async def test_plan_passes_previous_intent_to_prompt():
    """previous_intent 需要被传到 LLM prompt 中."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["new_loan_amount"], dimensions=["region"]),
    ])
    prev = ParsedIntent(metrics=["new_loan_amount"], filters={"product_type": "CL"})
    intent = await plan("再按地区切", llm=mock, previous_intent=prev)
    assert intent.dimensions == ["region"]
    # 检查 prompt 里含 previous_intent 信息
    assert len(mock.calls) == 1
    user_prompt = mock.calls[0]["user"]
    assert "product_type" in user_prompt or "CL" in user_prompt


@pytest.mark.asyncio
async def test_plan_without_previous_intent_works():
    """previous_intent 缺省时不影响正常解析."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["customer_count"]),
    ])
    intent = await plan("总客户数", llm=mock)
    assert intent.metrics == ["customer_count"]


@pytest.mark.asyncio
async def test_plan_previous_intent_none_prompt_no_context_block():
    """previous_intent=None 时，prompt 不含"上下文"区块."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["approval_rate"]),
    ])
    await plan("审批通过率", llm=mock, previous_intent=None)
    user_prompt = mock.calls[0]["user"]
    assert "上一次的查询意图" not in user_prompt


@pytest.mark.asyncio
async def test_plan_previous_intent_present_prompt_has_context_block():
    """previous_intent 存在时，prompt 含多轮上下文说明."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["approval_rate"]),
    ])
    prev = ParsedIntent(metrics=["approval_rate"], granularity="month")
    await plan("再按渠道拆", llm=mock, previous_intent=prev)
    user_prompt = mock.calls[0]["user"]
    assert "上一次的查询意图" in user_prompt
    assert "approval_rate" in user_prompt
