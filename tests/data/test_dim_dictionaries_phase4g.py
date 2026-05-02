"""Phase 4g 静态字典单测（drawdown/feature/model）."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.generators.static_dictionaries import (
    get_drawdown_rules, get_feature_variables, get_models,
)
from xs_abi.data.schema import create_schema


def test_dim_drawdown_rule_in_schema(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dim_drawdown_rule").fetchall()}
    assert {"rule_id", "rule_name", "category", "severity"} <= cols
    con.close()


def test_dim_feature_variable_in_schema(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dim_feature_variable").fetchall()}
    assert {"feature_name", "feature_label", "data_source", "certified"} <= cols
    con.close()


def test_dim_model_in_schema(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dim_model").fetchall()}
    assert {"model_name", "model_version", "status", "model_type"} <= cols
    con.close()


def test_get_drawdown_rules():
    df = get_drawdown_rules()
    assert len(df) == 8
    assert "DR_SINGLE_LIMIT" in df["rule_id"].values


def test_get_feature_variables():
    df = get_feature_variables()
    assert len(df) >= 15
    # 现有生产变量必须在
    assert {"age", "credit_score_bin", "income_level_num"} <= set(df["feature_name"])


def test_get_models():
    df = get_models()
    assert len(df) == 5
    active = df[df["status"] == "ACTIVE"]
    assert len(active) == 3   # model_v2 + model_fraud + model_rating
    staging = df[df["status"] == "STAGING"]
    assert len(staging) == 1  # model_v3


def test_build_emits_3_dim_tables(tmp_path):
    out = tmp_path / "test.duckdb"
    from xs_abi.data.build import build
    build(Path("semantic/config/seed.yml"), out, seed=42)
    con = duckdb.connect(str(out), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM dim_drawdown_rule").fetchone()[0] == 8
    assert con.execute("SELECT COUNT(*) FROM dim_feature_variable").fetchone()[0] >= 15
    assert con.execute("SELECT COUNT(*) FROM dim_model").fetchone()[0] == 5
    con.close()
