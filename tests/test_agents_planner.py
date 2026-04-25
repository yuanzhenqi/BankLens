"""Planner agent — query → ParsedIntent."""
from __future__ import annotations

import pytest

from xs_abi.agents.planner import plan
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


@pytest.mark.asyncio
async def test_plan_extracts_metric_and_time():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(
            metrics=["不良率"],
            dimensions=[],
            filters={"product_type": "CL"},
            time_range={"start": "2026-03-01", "end": "2026-03-31"},
            granularity="month",
        ),
    ])
    intent = await plan("今年三月份消费贷的不良率", llm=mock)
    assert intent.metrics == ["不良率"]
    assert intent.time_range["start"] == "2026-03-01"
    assert intent.granularity == "month"


@pytest.mark.asyncio
async def test_plan_passes_user_query_to_prompt():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["放款额"]),
    ])
    await plan("Q1 消费贷新增放款金额", llm=mock)
    assert len(mock.calls) == 1
    assert "Q1 消费贷新增放款金额" in mock.calls[0]["user"]


@pytest.mark.asyncio
async def test_plan_handles_dimension_split():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["在贷余额"], dimensions=["product_type"]),
    ])
    intent = await plan("在贷余额按产品类型拆", llm=mock)
    assert intent.dimensions == ["product_type"]
