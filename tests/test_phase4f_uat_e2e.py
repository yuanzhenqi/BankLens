"""Phase 4f Task 28 — UAT E2E NL2SQL spot-check (M6 closure).

验证 6 个代表性 NL query 通过 A composer 直接执行并返回合理行数：
- 无 C fallback（即 metric_name in COMPOSERS）
- SQL 执行成功（DuckDB 不报错）
- 行数 >= min_rows

每个 case 一个 pytest function，方便独立定位。
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS

# ---------------------------------------------------------------------------
# session-scoped 连接 — read_only，避免并发写冲突
# ---------------------------------------------------------------------------

DB_PATH = Path("duckdb/xs_abi.duckdb")


@pytest.fixture(scope="session")
def con():
    """Read-only DuckDB connection, auto-built if absent."""
    if not DB_PATH.exists():
        from xs_abi.data.build import build
        import yaml

        seed_path = Path("semantic/config/seed.yml")
        build(seed_path, DB_PATH, seed=42)
    conn = duckdb.connect(str(DB_PATH), read_only=True)
    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

def _run(con, intent: ParsedIntent) -> list:
    """Compose A-path SQL and execute; return rows."""
    metric = intent.metrics[0]
    assert metric in COMPOSERS, f"{metric} 不在 COMPOSERS（走了 C 路径）"
    sql = COMPOSERS[metric](intent)
    return con.execute(sql).fetchall()


# ---------------------------------------------------------------------------
# Case 1: 各产品 D7 首逾率
# NL: "各产品 D7 首逾率"
# expect: fpd_d7_rate × product_type >= 2 rows
# ---------------------------------------------------------------------------

def test_case1_fpd_d7_rate_by_product(con):
    """各产品 D7 首逾率 → fpd_d7_rate × product_type."""
    intent = ParsedIntent(
        metrics=["fpd_d7_rate"],
        dimensions=["product_type"],
        filters={},
    )
    rows = _run(con, intent)
    assert len(rows) >= 2, f"期望 >=2 行（按产品类型分组），实际 {len(rows)}"


# ---------------------------------------------------------------------------
# Case 2: 首逾情况 (KPI bundle via fpd_overview)
# NL: "首逾情况"
# expect: fpd_d1_rate, fpd_d7_rate, fpd_d30_rate 各 >= 1 row
# ---------------------------------------------------------------------------

def test_case2_fpd_overview_d1(con):
    """首逾情况 KPI bundle — fpd_d1_rate."""
    intent = ParsedIntent(metrics=["fpd_d1_rate"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"fpd_d1_rate 无数据，实际 {len(rows)}"


def test_case2_fpd_overview_d7(con):
    """首逾情况 KPI bundle — fpd_d7_rate."""
    intent = ParsedIntent(metrics=["fpd_d7_rate"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"fpd_d7_rate 无数据，实际 {len(rows)}"


def test_case2_fpd_overview_d30(con):
    """首逾情况 KPI bundle — fpd_d30_rate."""
    intent = ParsedIntent(metrics=["fpd_d30_rate"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"fpd_d30_rate 无数据，实际 {len(rows)}"


# ---------------------------------------------------------------------------
# Case 3: 授信概览 (KPI bundle via credit_overview)
# NL: "授信概览"
# expect: credit_grant_amount, credit_grant_count, credit_utilization 各 >= 1 row
# ---------------------------------------------------------------------------

def test_case3_credit_overview_amount(con):
    """授信概览 KPI bundle — credit_grant_amount."""
    intent = ParsedIntent(metrics=["credit_grant_amount"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"credit_grant_amount 无数据，实际 {len(rows)}"


def test_case3_credit_overview_count(con):
    """授信概览 KPI bundle — credit_grant_count."""
    intent = ParsedIntent(metrics=["credit_grant_count"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"credit_grant_count 无数据，实际 {len(rows)}"


def test_case3_credit_overview_utilization(con):
    """授信概览 KPI bundle — credit_utilization."""
    intent = ParsedIntent(metrics=["credit_utilization"], filters={})
    rows = _run(con, intent)
    assert len(rows) >= 1, f"credit_utilization 无数据，实际 {len(rows)}"


# ---------------------------------------------------------------------------
# Case 4: 在逾分布按 stage
# NL: "在逾分布按 stage"
# expect: current_overdue_count × overdue_stage_basic >= 2 rows
# ---------------------------------------------------------------------------

def test_case4_overdue_dist_by_stage(con):
    """在逾分布按 stage → current_overdue_count × overdue_stage_basic."""
    intent = ParsedIntent(
        metrics=["current_overdue_count"],
        dimensions=["overdue_stage_basic"],
        filters={},
    )
    rows = _run(con, intent)
    assert len(rows) >= 2, f"期望 >=2 行（按逾期阶段分组），实际 {len(rows)}"


# ---------------------------------------------------------------------------
# Case 5: 各渠道放款客户数
# NL: "各渠道放款客户数"
# expect: disbursement_customer_count × channel >= 2 rows
# ---------------------------------------------------------------------------

def test_case5_disbursement_by_channel(con):
    """各渠道放款客户数 → disbursement_customer_count × channel."""
    intent = ParsedIntent(
        metrics=["disbursement_customer_count"],
        dimensions=["channel"],
        filters={},
    )
    rows = _run(con, intent)
    assert len(rows) >= 2, f"期望 >=2 行（按渠道分组），实际 {len(rows)}"


# ---------------------------------------------------------------------------
# Case 6: 消费贷客户授信使用率
# NL: "消费贷客户授信使用率"
# expect: credit_utilization with filter product_type=CL >= 1 row
# ---------------------------------------------------------------------------

def test_case6_credit_utilization_cl_filter(con):
    """消费贷客户授信使用率 → credit_utilization filter product_type=CL."""
    intent = ParsedIntent(
        metrics=["credit_utilization"],
        filters={"product_type": "CL"},
    )
    rows = _run(con, intent)
    assert len(rows) >= 1, f"期望 >=1 行（消费贷授信使用率），实际 {len(rows)}"
