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


import numpy as np
import pandas as pd

from xs_abi.data.generators.credit_grant import gen_credit_grant
from xs_abi.data.config import CreditGrantConfig


def test_gen_credit_grant_shape_and_invariants():
    cfg = CreditGrantConfig(
        grant_probabilities={"CC": 1.0, "CL": 1.0, "AUTO": 1.0},
        score_multiplier=[1.6, 1.2, 1.0, 0.8, 0.6],
        status_distribution={"ACTIVE": 1.0, "EXPIRED": 0.0, "FROZEN": 0.0},
        base_limits={"high":   {"CC": 50000, "CL": 200000, "AUTO": 500000},
                     "mid":    {"CC": 30000, "CL": 100000, "AUTO": 300000},
                     "low":    {"CC": 10000, "CL": 50000,  "AUTO": 100000}},
        expire_days=730,
    )
    customers = pd.DataFrame({
        "cust_id": ["C001", "C002"],
        "income_level": ["high", "low"],
        "credit_score_bin": [0, 4],
        "register_date": [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-06-01")],
    })
    loans = pd.DataFrame({
        "cust_id": ["C001"],
        "product_type": ["CC"],
        "loan_status": ["NORMAL"],
        "principal_balance": [10000.0],
    })
    rng = np.random.default_rng(42)

    df = gen_credit_grant(customers, loans, cfg, rng)

    assert len(df) == 2 * 3  # 2 客户 × 3 产品（全发）
    assert {"grant_id", "cust_id", "product_type", "credit_limit",
            "used_amount", "grant_date", "expire_date", "status"} <= set(df.columns)
    # 主键唯一
    assert df["grant_id"].is_unique
    # used_amount 来自 loans
    c001_cc = df[(df.cust_id == "C001") & (df.product_type == "CC")].iloc[0]
    assert c001_cc.used_amount == 10000.0
    c002_cc = df[(df.cust_id == "C002") & (df.product_type == "CC")].iloc[0]
    assert c002_cc.used_amount == 0.0
    # credit_limit > 0
    assert (df["credit_limit"] > 0).all()
    # status 全 ACTIVE
    assert (df["status"] == "ACTIVE").all()


def test_gen_credit_grant_used_only_normal_overdue():
    """CHARGED_OFF/CLOSED 的 loan 不计入 used_amount."""
    cfg = CreditGrantConfig(
        grant_probabilities={"CC": 1.0, "CL": 0.0, "AUTO": 0.0},
        score_multiplier=[1.0]*5,
        status_distribution={"ACTIVE": 1.0, "EXPIRED": 0.0, "FROZEN": 0.0},
        base_limits={"mid": {"CC": 30000, "CL": 100000, "AUTO": 300000}},
        expire_days=730,
    )
    customers = pd.DataFrame({
        "cust_id": ["C001"],
        "income_level": ["mid"],
        "credit_score_bin": [2],
        "register_date": [pd.Timestamp("2024-01-01")],
    })
    loans = pd.DataFrame({
        "cust_id": ["C001", "C001", "C001"],
        "product_type": ["CC", "CC", "CC"],
        "loan_status": ["NORMAL", "CHARGED_OFF", "OVERDUE"],
        "principal_balance": [5000.0, 7000.0, 3000.0],
    })
    rng = np.random.default_rng(0)
    df = gen_credit_grant(customers, loans, cfg, rng)
    assert df.iloc[0].used_amount == 8000.0  # NORMAL + OVERDUE


def test_gen_credit_grant_is_deterministic():
    """同 seed → 同 DataFrame（保护 RNG 消费顺序不被破坏）."""
    cfg = CreditGrantConfig(
        grant_probabilities={"CC": 0.5, "CL": 0.5, "AUTO": 0.5},
        score_multiplier=[1.6, 1.2, 1.0, 0.8, 0.6],
        status_distribution={"ACTIVE": 0.95, "EXPIRED": 0.04, "FROZEN": 0.01},
        base_limits={"mid": {"CC": 30000, "CL": 100000, "AUTO": 300000}},
        expire_days=730,
    )
    customers = pd.DataFrame({
        "cust_id": [f"C{i:03d}" for i in range(20)],
        "income_level": ["mid"] * 20,
        "credit_score_bin": [2] * 20,
        "register_date": [pd.Timestamp("2024-01-01")] * 20,
    })
    loans = pd.DataFrame(columns=["cust_id", "product_type", "loan_status", "principal_balance"])

    df1 = gen_credit_grant(customers, loans, cfg, np.random.default_rng(42))
    df2 = gen_credit_grant(customers, loans, cfg, np.random.default_rng(42))
    pd.testing.assert_frame_equal(df1, df2)


def test_build_emits_credit_grant_rows(tmp_path):
    """完整 build 后 dwd_credit_grant 应有数据."""
    from pathlib import Path
    import duckdb
    from xs_abi.data.build import build

    out = tmp_path / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)

    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dwd_credit_grant").fetchone()[0]
    assert n > 5000, f"credit_grant 行数过少: {n}"

    # 主键唯一
    dup = con.execute(
        "SELECT grant_id, COUNT(*) FROM dwd_credit_grant "
        "GROUP BY grant_id HAVING COUNT(*) > 1"
    ).fetchall()
    assert dup == [], f"grant_id 重复: {dup[:3]}"
    con.close()
