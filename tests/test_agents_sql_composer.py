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
    intent = ParsedIntent(
        metrics=["放款额"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
        granularity="month",
    )
    linked = [LinkedMetric(name="new_loan_amount", confidence=0.9,
                          matched_synonym="放款额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "'2026-03'" in sql
    assert "SUM(loan_amount)" in sql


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
    assert "'2026-03'" in sql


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
