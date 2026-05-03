"""Phase 4j T2: run_with_intent 支持 multi-metric KPI bundle."""
import pytest
from pathlib import Path

from xs_abi.agents.orchestrator import run_with_intent
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


@pytest.mark.asyncio
async def test_multi_metric_returns_kpi_bundle():
    """3 个 metric × dim=income_level → result.kpi_bundle 含 3 个 entry."""
    intent = ParsedIntent(
        metrics=["new_loan_amount", "disbursement_customer_count", "avg_loan_amount"],
        dimensions=["income_level"],
        granularity="month",
        filters={},
    )
    llm = MockLLMClient(json_responses=[])
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        pytest.skip("duckdb missing")

    final = None
    async for u in run_with_intent(intent, "[控件] 按收入分层", db_path, llm):
        if u.kind == "final_result":
            final = u.payload
    assert final is not None
    assert final.kpi_bundle is not None
    assert len(final.kpi_bundle) == 3
    metric_names = {e.get("metric") for e in final.kpi_bundle}
    assert metric_names == {"new_loan_amount", "disbursement_customer_count", "avg_loan_amount"}
    # 每个 entry 都有 income_level 列（dim 切片生效）
    for e in final.kpi_bundle:
        assert "income_level" in e["columns"]
    # 不是 heatmap
    assert final.chart_type != "heatmap"
    # 没用到 LLM（全 A 路径）
    assert len(llm.calls) == 0


@pytest.mark.asyncio
async def test_single_metric_unchanged():
    """单 metric 仍走简化路径（不破现有行为）."""
    intent = ParsedIntent(metrics=["fpd_d7_rate"], dimensions=["product_type"])
    llm = MockLLMClient(json_responses=[])
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        pytest.skip("duckdb missing")

    final = None
    async for u in run_with_intent(intent, "test", db_path, llm):
        if u.kind == "final_result":
            final = u.payload
    assert final is not None
    assert final.kpi_bundle is None  # 单 metric 不装 bundle
    assert "fpd_d7_rate" in final.sql.lower()
