"""orchestrator.run_with_intent 短路测试."""
from pathlib import Path

import pytest

from xs_abi.agents.orchestrator import run_with_intent
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


@pytest.mark.asyncio
async def test_run_with_intent_a_path():
    """A 路径 — fpd_d7_rate × product_type."""
    intent = ParsedIntent(
        metrics=["fpd_d7_rate"], dimensions=["product_type"], filters={},
    )
    llm = MockLLMClient(json_responses=[])
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        pytest.skip("duckdb/xs_abi.duckdb not built")

    final_state = None
    async for update in run_with_intent(intent, "[控件] D7 首逾率 × 产品", db_path, llm):
        if update.kind == "final_result":
            final_state = update.payload
    assert final_state is not None
    assert final_state.sql is not None
    assert final_state.rows is not None
    assert len(final_state.rows) >= 2  # 多产品


@pytest.mark.asyncio
async def test_run_with_intent_skips_planner():
    """run_with_intent 不应消耗 LLM（A 路径）."""
    intent = ParsedIntent(metrics=["new_loan_amount"], dimensions=["channel"])
    llm = MockLLMClient(json_responses=[])  # 空 — 如果走 planner/LLM 会报错
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        pytest.skip("duckdb/xs_abi.duckdb not built")

    rows_count = 0
    async for update in run_with_intent(intent, "[控件] 各渠道放款金额", db_path, llm):
        if update.kind == "final_result" and update.payload.rows:
            rows_count = len(update.payload.rows)
    assert rows_count >= 2
    # MockLLM 没收到任何 call（A 路径不需要 LLM）
    assert len(llm.calls) == 0
