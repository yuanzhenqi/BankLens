"""Phase 4g UAT — 8 query 全 A 路径."""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS

DB_PATH = Path("duckdb/xs_abi.duckdb")


@pytest.fixture(scope="module")
def db():
    if not DB_PATH.exists():
        from xs_abi.data.build import build
        seed_path = Path("semantic/config/seed.yml")
        build(seed_path, DB_PATH, seed=42)
    conn = duckdb.connect(str(DB_PATH), read_only=True)
    yield conn
    conn.close()


def test_uat_1_reject_reason_distribution(db):
    """近 3 个月最大的拒绝原因."""
    intent = ParsedIntent(metrics=["reject_reason_count"], dimensions=["reason_code"])
    assert "reject_reason_count" in COMPOSERS, "reject_reason_count 不在 COMPOSERS（走了 C 路径）"
    sql = COMPOSERS["reject_reason_count"](intent)
    rows = db.execute(sql).fetchall()
    assert len(rows) >= 5, f"期望 >=5 个原因有数据，实际 {len(rows)}"


def test_uat_2_fraud_blocked_count(db):
    """反欺诈这个月拦了多少."""
    intent = ParsedIntent(metrics=["fraud_detection_count"], filters={"is_flagged": "true"})
    assert "fraud_detection_count" in COMPOSERS, "fraud_detection_count 不在 COMPOSERS"
    sql = COMPOSERS["fraud_detection_count"](intent)
    val = db.execute(sql).fetchone()[0]
    assert val is not None and val > 0, f"期望 >0 条欺诈拦截记录，实际 {val}"


def test_uat_3_model_ks_by_version(db):
    """各模型版本的 KS 对比."""
    intent = ParsedIntent(metrics=["model_ks"], dimensions=["model_name"])
    assert "model_ks" in COMPOSERS, "model_ks 不在 COMPOSERS"
    sql = COMPOSERS["model_ks"](intent)
    rows = db.execute(sql).fetchall()
    by_model = {r[0]: float(r[1]) for r in rows if r[1] is not None}
    assert len(by_model) >= 2, f"期望 >=2 个模型版本的 KS 数据，实际: {by_model}"


def test_uat_4_credit_rule_hit_age(db):
    """规则 CR_AGE_RANGE 命中量."""
    intent = ParsedIntent(metrics=["credit_rule_hit_count"], filters={"rule_id": "CR_AGE_RANGE"})
    assert "credit_rule_hit_count" in COMPOSERS, "credit_rule_hit_count 不在 COMPOSERS"
    sql = COMPOSERS["credit_rule_hit_count"](intent)
    val = db.execute(sql).fetchone()[0]
    assert val is not None and val > 0, f"期望 CR_AGE_RANGE 有命中记录，实际 {val}"


def test_uat_5_rating_distribution_by_product(db):
    """各产品 A 级客群分布."""
    intent = ParsedIntent(
        metrics=["customer_rating_count"],
        dimensions=["product_type", "rating_grade"],
    )
    assert "customer_rating_count" in COMPOSERS, "customer_rating_count 不在 COMPOSERS"
    sql = COMPOSERS["customer_rating_count"](intent)
    rows = db.execute(sql).fetchall()
    grades = {r[1] for r in rows if r[1] is not None}
    assert len(grades) >= 2, f"期望 >=2 个评级档位有数据，实际: {grades}"


def test_uat_6_a_level_credit_utilization(db):
    """A 级客户授信使用率（依赖 dwm_credit_line.rating_grade 字段）."""
    n_a = db.execute(
        "SELECT COUNT(*) FROM dwm_credit_line WHERE rating_grade='A' AND status='ACTIVE'"
    ).fetchone()[0]
    assert n_a > 0, f"期望 dwm_credit_line 中有 rating_grade='A' 的 ACTIVE 授信，实际 {n_a}"
    util = db.execute(
        "SELECT SUM(used_amount)*1.0/NULLIF(SUM(credit_limit),0) "
        "FROM dwm_credit_line WHERE rating_grade='A' AND status='ACTIVE'"
    ).fetchone()[0]
    assert util is not None, "A 级客户授信使用率为 NULL"
    assert 0 <= float(util) <= 1, f"授信使用率 {util} 超出 [0,1] 范围"


def test_uat_7_fraud_score_by_channel(db):
    """欺诈分按渠道（验证 dwm_application.fraud_score 字段）."""
    rows = db.execute(
        "SELECT channel, AVG(fraud_score) FROM dwm_application GROUP BY channel"
    ).fetchall()
    assert len(rows) >= 3, f"期望 >=3 个渠道的欺诈分数据，实际 {len(rows)}"
    for ch, avg in rows:
        if avg is not None:
            assert 0 <= float(avg) <= 1, f"渠道 {ch} 欺诈均分 {avg} 超出 [0,1]"


def test_uat_8_decision_overview_metric_group(db):
    """metric_group: decision_overview = [approval_rate, reject_rate, fraud_block_rate]."""
    from xs_abi.semantic.loader import load_directory
    layer = load_directory(Path("semantic/models"))
    credit = next(d for d in layer.domains if d.domain == "credit_application")
    groups = credit.metric_groups or {}
    assert "decision_overview" in groups, f"decision_overview 不在 metric_groups，现有: {list(groups.keys())}"
    assert set(groups["decision_overview"]) == {"approval_rate", "reject_rate", "fraud_block_rate"}, (
        f"decision_overview 内容不符，实际: {groups['decision_overview']}"
    )
    # 三个 metric 都在 COMPOSERS（A 路径）
    for m in groups["decision_overview"]:
        assert m in COMPOSERS, f"{m} 不在 COMPOSERS（走了 C 路径）"
