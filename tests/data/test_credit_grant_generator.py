"""dwd_credit_grant schema + generator 单测."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.config import load_config
from xs_abi.data.schema import ALL_TABLES, create_schema


def test_dwd_credit_grant_in_all_tables():
    assert "dwd_credit_grant" in ALL_TABLES


def test_dwd_credit_grant_create_schema(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_credit_grant").fetchall()}
    expected = {"grant_id", "cust_id", "product_type", "credit_limit",
                "used_amount", "grant_date", "expire_date", "status"}
    assert cols >= expected
    con.close()


def test_credit_grant_config_loads():
    cfg = load_config(Path("semantic/config/seed.yml"))
    cg = cfg.credit_grant
    assert set(cg.grant_probabilities.keys()) == {"CC", "CL", "AUTO"}
    assert cg.status_distribution["ACTIVE"] >= 0.9
    assert len(cg.score_multiplier) == 5  # 5 个 score_bin
    assert cg.base_limits  # income_level → product → base limit


def test_credit_grant_base_limits_match_income_levels():
    """跨配置一致性：base_limits 的 key 必须是 customer.income_levels 子集."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert set(cfg.credit_grant.base_limits) <= set(cfg.customer.income_levels)
