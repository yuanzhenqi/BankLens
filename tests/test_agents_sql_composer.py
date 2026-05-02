"""SQL Composer A 路径 = 模板组装；C 路径 = LLM 自由生成."""
from __future__ import annotations

from pydantic import BaseModel

import pytest

from xs_abi.agents.sql_composer import compose_a, compose_c
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.mock import MockLLMClient


# ===== Path A =====

def test_compose_a_overdue_rate_with_filters():
    intent = ParsedIntent(
        metrics=["不良率"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, rationale = compose_a(intent, linked)
    assert "overdue_days >= 90" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    assert "product_type = 'CL'" in sql
    assert "A 路径" in rationale


def test_compose_a_new_loan_amount_uses_month():
    # Phase 4f M3: new_loan_amount migrated to dwm_disbursement, SUM(disbursement_amount)
    intent = ParsedIntent(
        metrics=["放款额"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
        granularity="month",
    )
    linked = [LinkedMetric(name="new_loan_amount", confidence=0.9,
                          matched_synonym="放款额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'" in sql
    assert "SUM(disbursement_amount)" in sql


def test_compose_a_principal_balance_no_filters():
    intent = ParsedIntent(
        metrics=["余额"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="principal_balance", confidence=0.9,
                          matched_synonym="余额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "SUM(principal_balance)" in sql
    assert "stat_date = DATE '2026-03-31'" in sql


def test_compose_a_approval_rate_uses_month():
    intent = ParsedIntent(
        metrics=["通过率"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
        granularity="month",
    )
    linked = [LinkedMetric(name="approval_rate", confidence=0.9,
                          matched_synonym="通过率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "apply_status='APPROVED'" in sql
    assert "BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'" in sql


def test_compose_a_with_dimension_groups_by_time():
    """带 dimensions 走时间序列变体（GROUP BY month）."""
    intent = ParsedIntent(
        metrics=["不良率"],
        dimensions=["stat_date"],
        granularity="month",
        filters={"product_type": "CL"},
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "GROUP BY" in sql.upper()
    assert "BETWEEN DATE '2025-04-01' AND DATE '2026-03-31'" in sql


def test_compose_a_unknown_metric_falls_back_to_c():
    intent = ParsedIntent(metrics=["未知"])
    linked = [LinkedMetric(name="not_in_metric_sql", confidence=0.9,
                          matched_synonym="未知", reason="")]
    with pytest.raises(KeyError):
        compose_a(intent, linked)


# ===== Path C =====

@pytest.mark.asyncio
async def test_compose_c_calls_llm_with_schema_and_query():
    mock = MockLLMClient(json_responses=[
        _ComposerCMockResp(
            sql="SELECT COUNT(*) AS n FROM dws_loan_daily_snapshot WHERE loan_status='NORMAL'",
            rationale="未治理 — LLM 自由生成",
        ),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    sql, rationale = await compose_c(intent, "30 岁以下客户多少", llm=mock)
    assert "SELECT" in sql
    assert "未治理" in rationale or "LLM" in rationale
    # prompt 含 schema 和原 query
    assert "30 岁以下客户多少" in mock.calls[0]["user"]
    assert "dws_loan_daily_snapshot" in mock.calls[0]["user"]


@pytest.mark.asyncio
async def test_compose_c_uses_few_shot_examples():
    mock = MockLLMClient(json_responses=[
        _ComposerCMockResp(sql="SELECT 1", rationale="ok"),
    ])
    await compose_c(ParsedIntent(metrics=["客户数"]), "客户多少", llm=mock)
    user_prompt = mock.calls[0]["user"]
    # few_shot_examples 至少含 1 个示例 SQL（如 SUM(loan_amount)）
    assert "SUM" in user_prompt or "COUNT" in user_prompt


class _ComposerCMockResp(BaseModel):
    sql: str
    rationale: str


# ===== Phase 4a: A 路径扩展 =====


def test_compose_a_overdue_rate_month_trend():
    intent = ParsedIntent(
        metrics=["不良率"],
        granularity="month",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, rationale = compose_a(intent, linked)
    assert "GROUP BY month" in sql
    assert "AS month" in sql
    assert "A 路径" in rationale


def test_compose_a_principal_balance_dim_split():
    intent = ParsedIntent(
        metrics=["余额"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="principal_balance", confidence=0.9,
                          matched_synonym="余额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "SELECT product_type" in sql
    assert "GROUP BY product_type" in sql


def test_compose_a_two_dim_crossing():
    intent = ParsedIntent(
        metrics=["不良率"],
        granularity="month",
        dimensions=["channel"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "GROUP BY month, channel" in sql


def test_compose_a_unsupported_raises_unsupported_dimensions():
    """不支持的维度抛 UnsupportedDimensions（不再 KeyError）."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["不良率"], dimensions=["age_group"],
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    with pytest.raises(UnsupportedDimensions):
        compose_a(intent, linked)


def test_compose_a_unknown_metric_raises_keyerror():
    """治理库没有的 metric 仍抛 KeyError（与 Phase 3 一致）."""
    intent = ParsedIntent(metrics=["未知"])
    linked = [LinkedMetric(name="not_in_composers", confidence=0.9,
                          matched_synonym="未知", reason="")]
    with pytest.raises(KeyError):
        compose_a(intent, linked)
