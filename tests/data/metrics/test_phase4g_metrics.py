"""Phase 4g metric 单测."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.build import build
from xs_abi.data.metrics import COMPOSERS


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("phase4g_metrics") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_fraud_detection_count(db):
    intent = ParsedIntent(metrics=["fraud_detection_count"], dimensions=["fraud_type"], filters={})
    sql = COMPOSERS["fraud_detection_count"](intent)
    assert "dwd_fraud_detection" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    # 多种 fraud_type，加 NULL 一行（is_flagged=False）
    assert len(rows) >= 2
    con.close()


def test_fraud_block_rate(db):
    intent = ParsedIntent(metrics=["fraud_block_rate"])
    sql = COMPOSERS["fraud_block_rate"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert 0.02 <= float(val) <= 0.10
    con.close()


def test_fraud_score_avg_within_range(db):
    intent = ParsedIntent(metrics=["fraud_score_avg"])
    sql = COMPOSERS["fraud_score_avg"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert 0 <= float(val) <= 1
    con.close()


def test_reject_reason_count(db):
    intent = ParsedIntent(metrics=["reject_reason_count"], dimensions=["reason_code"], filters={})
    sql = COMPOSERS["reject_reason_count"](intent)
    assert "dwd_reject_reason" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 5  # at least 5 reasons
    con.close()


def test_credit_rule_hit_count_single_rule(db):
    intent = ParsedIntent(metrics=["credit_rule_hit_count"], filters={"rule_id": "CR_AGE_RANGE"})
    sql = COMPOSERS["credit_rule_hit_count"](intent)
    assert "CR_AGE_RANGE" in sql
    assert "LIKE" in sql
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert val > 0  # 至少有一条命中
    con.close()


def test_credit_rule_hit_count_no_rule_filter(db):
    intent = ParsedIntent(metrics=["credit_rule_hit_count"], filters={})
    sql = COMPOSERS["credit_rule_hit_count"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert val > 40000  # 应该等于全部决策数（每条都有 rule_hit）
    con.close()


def test_credit_rule_coverage_rate(db):
    intent = ParsedIntent(metrics=["credit_rule_coverage_rate"])
    sql = COMPOSERS["credit_rule_coverage_rate"](intent)
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert 0.99 <= float(val) <= 1.0  # M2a 后所有决策都有 rule_hit
    con.close()


def test_customer_rating_count(db):
    intent = ParsedIntent(metrics=["customer_rating_count"], dimensions=["rating_grade"], filters={})
    sql = COMPOSERS["customer_rating_count"](intent)
    assert "dwd_customer_rating" in sql
    assert "expire_date IS NULL" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    grades = {r[0] for r in rows}
    assert grades >= {"A", "B", "C", "D"}
    con.close()


def test_customer_rating_distribution_sums_to_one(db):
    intent = ParsedIntent(metrics=["customer_rating_distribution"], dimensions=["rating_grade"], filters={})
    sql = COMPOSERS["customer_rating_distribution"](intent)
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    total = sum(float(r[-1]) for r in rows if r[-1] is not None)
    assert abs(total - 1.0) < 0.01  # 4 grade 占比和 ≈ 1
    con.close()


def test_feature_count(db):
    intent = ParsedIntent(metrics=["feature_count"], dimensions=["data_source"])
    sql = COMPOSERS["feature_count"](intent)
    assert "dim_feature_variable" in sql
    assert "certified = TRUE" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    sources = {r[0] for r in rows}
    assert sources >= {"申请表", "行内行为"}


def test_model_active_count(db):
    intent = ParsedIntent(metrics=["model_active_count"])
    sql = COMPOSERS["model_active_count"](intent)
    assert "dim_model" in sql
    assert "status = 'ACTIVE'" in sql
    con = duckdb.connect(str(db), read_only=True)
    val = con.execute(sql).fetchone()[0]
    assert val == 3  # v2 + fraud + rating
    con.close()


def test_scores_has_two_models(db):
    """scores 现在应该有 model_v2 + model_v3 两个模型."""
    con = duckdb.connect(str(db), read_only=True)
    models = {r[0] for r in con.execute(
        "SELECT DISTINCT model_name FROM dwd_model_score"
    ).fetchall()}
    assert {"model_v2", "model_v3"} <= models
    # 流量比例：v2 主力 (~90%), v3 灰度 (~10%)
    counts = dict(con.execute(
        "SELECT model_name, COUNT(*) FROM dwd_model_score GROUP BY model_name"
    ).fetchall())
    total = sum(counts.values())
    v2_share = counts.get("model_v2", 0) / total
    v3_share = counts.get("model_v3", 0) / total
    assert 0.85 <= v2_share <= 0.95, f"v2 share {v2_share:.3f}"
    assert 0.05 <= v3_share <= 0.15, f"v3 share {v3_share:.3f}"
    con.close()


def test_monitor_has_v3_rows(db):
    """model_v3 应该有 monitor 行."""
    con = duckdb.connect(str(db), read_only=True)
    n = con.execute(
        "SELECT COUNT(*) FROM dws_model_monitor_daily WHERE model_name='model_v3'"
    ).fetchone()[0]
    assert n > 0, "model_v3 在 monitor 表中没有任何行"
    con.close()


def test_model_decision_share(db):
    intent = ParsedIntent(metrics=["model_decision_share"], dimensions=["model_name"], filters={})
    sql = COMPOSERS["model_decision_share"](intent)
    assert "dwd_model_score" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    by_model = {r[0]: float(r[1]) for r in rows}
    assert "model_v2" in by_model
    assert "model_v3" in by_model
    assert abs(sum(by_model.values()) - 1.0) < 0.01
    con.close()
