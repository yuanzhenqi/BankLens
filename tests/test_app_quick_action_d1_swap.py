"""Phase 4k T1: 切换 D1 后状态正确."""
from pathlib import Path

import pytest

from xs_abi.app.api import QueryResult
from xs_abi.app.state import AppState


def _make_kpi_result():
    """模拟 multi-metric KPI bundle 结果."""
    return QueryResult(
        metric="fpd_d1_rate",  # bundle 第一个 entry 的 metric
        path="A", certified=True,
        columns=["month", "fpd_d1_rate"],
        rows=[["2024-01", 0.05], ["2024-02", 0.06]],
        sql="SELECT...",
        chart_type="line",
        duration_ms=10,
        kpi_bundle=[
            {"metric": "fpd_d1_rate", "columns": ["month", "fpd_d1_rate"], "rows": [["2024-01", 0.05]]},
            {"metric": "fpd_d7_rate", "columns": ["month", "fpd_d7_rate"], "rows": [["2024-01", 0.03]]},
            {"metric": "fpd_d30_rate", "columns": ["month", "fpd_d30_rate"], "rows": [["2024-01", 0.01]]},
        ],
        parsed_intent={"metrics": ["fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"]},
    )


def _make_d1_single_result():
    """模拟 D1 单 metric 结果."""
    return QueryResult(
        metric="fpd_d1_rate",
        path="A", certified=True,
        columns=["month", "fpd_d1_rate"],
        rows=[["2024-01", 0.05], ["2024-02", 0.06]] * 10,
        sql="SELECT...",
        chart_type="line",
        duration_ms=10,
        kpi_bundle=None,
        parsed_intent={"metrics": ["fpd_d1_rate"]},
    )


def test_replace_latest_result_with_d1_clears_kpi_bundle():
    """从 KPI bundle (3 entries) 切到 D1 (单 metric) 后，state.results[-1].kpi_bundle 应为 None."""
    s = AppState()
    s.finish_query(_make_kpi_result())
    assert s.results[-1].kpi_bundle is not None and len(s.results[-1].kpi_bundle) == 3

    s.replace_latest_result(_make_d1_single_result())
    assert s.results[-1].kpi_bundle is None  # 被替换为单 metric
    assert s.results[-1].metric == "fpd_d1_rate"
    assert len(s.results[-1].rows) == 20


def test_parsed_intent_synced_after_replace():
    """replace_latest_result 后 result.parsed_intent 应携带单 metric intent."""
    s = AppState()
    s.finish_query(_make_kpi_result())
    # 初始：kpi bundle 的 parsed_intent 含 3 个 metric
    assert s.results[-1].parsed_intent["metrics"] == [
        "fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"
    ]

    s.replace_latest_result(_make_d1_single_result())
    # 替换后：单 metric intent
    assert s.results[-1].parsed_intent == {"metrics": ["fpd_d1_rate"]}
    assert s.is_loading is False
    assert s.error_message is None


def test_kpi_bundle_result_is_not_shown_after_d1_swap():
    """切换后 state.result.kpi_bundle 为 None — result_view 应走标准 tabs 路径."""
    s = AppState()
    s.finish_query(_make_kpi_result())
    s.replace_latest_result(_make_d1_single_result())

    r = s.result
    assert r is not None
    assert r.kpi_bundle is None
    assert r.chart_type == "line"
    assert r.rows  # 有数据


def test_run_with_intent_d1_returns_parsed_intent():
    """run_with_intent 单 metric 路径返回的 QueryResult.parsed_intent 不为 None."""
    import asyncio
    from pathlib import Path

    from xs_abi.agents.orchestrator import run_with_intent
    from xs_abi.agents.state import ParsedIntent
    from xs_abi.llm.mock import MockLLMClient

    db = Path("duckdb/xs_abi.duckdb")
    if not db.exists():
        pytest.skip("duckdb/xs_abi.duckdb not found — skipping integration test")

    intent = ParsedIntent(metrics=["fpd_d1_rate"], granularity="month", filters={})
    llm = MockLLMClient(json_responses=[])

    async def _run():
        final = None
        async for u in run_with_intent(intent, "[控件] D1", db, llm):
            if u.kind == "final_result":
                final = u.payload
        return final

    result = asyncio.run(_run())
    assert result is not None, "no final_result yielded"
    assert result.parsed_intent is not None, "parsed_intent is None — quick_action_bar 恢复会失败"
    assert result.kpi_bundle is None, "单 metric 不应有 kpi_bundle"
    assert result.metric == "fpd_d1_rate"
    assert len(result.rows) > 5
    assert result.chart_type == "line"
