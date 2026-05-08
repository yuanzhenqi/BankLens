"""dim_credit_rule + decisions.py 单一来源单测."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from xs_abi.data.generators.decisions import gen_decisions
from xs_abi.data.generators.static_dictionaries import get_credit_rules
from xs_abi.data.schema import create_schema


def test_dim_credit_rule_in_schema(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dim_credit_rule").fetchall()}
    assert {"rule_id", "rule_name", "rule_logic", "threshold",
            "applies_to_product", "category", "severity",
            "owner", "version", "effective_date"} <= cols
    con.close()


def test_get_credit_rules_returns_12_rules():
    df = get_credit_rules()
    assert len(df) == 12
    rule_ids = set(df["rule_id"])
    assert {"CR_AGE_RANGE", "CR_SCORE_THRESHOLD", "CR_FRAUD_BLOCK"} <= rule_ids


def test_decisions_rule_hit_uses_dictionary():
    """rule_hit 字符串里的 rule_id 必须全部在 dim_credit_rule 中."""
    valid_rules = set(get_credit_rules()["rule_id"])
    applies = pd.DataFrame({
        "apply_id":     [f"A{i:05d}" for i in range(50)],
        "cust_id":      [f"C{i:05d}" for i in range(50)],
        "apply_status": ["APPROVED"] * 50,
        "apply_date":   [pd.Timestamp("2025-01-01")] * 50,
    })
    scores = pd.DataFrame({
        "apply_id": applies["apply_id"],
        "score_bin": [2] * 50,
    })
    rng = np.random.default_rng(42)
    df = gen_decisions(applies, scores, rng)
    rules_in_hits = set()
    for s in df["rule_hit"]:
        rules_in_hits.update(s.split(","))
    assert rules_in_hits <= valid_rules, (
        f"rule_hit 中包含未登记规则: {rules_in_hits - valid_rules}"
    )


def test_build_emits_credit_rule_dim(tmp_path):
    out = tmp_path / "test.duckdb"
    from xs_abi.data.build import build
    build(Path("semantic/config/seed.yml"), out, seed=42)
    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dim_credit_rule").fetchone()[0]
    assert n == 12
    con.close()
