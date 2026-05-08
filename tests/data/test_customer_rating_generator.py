"""dwd_customer_rating + dim_rating_grade 单测."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from xs_abi.data.generators.customer_rating import gen_customer_rating
from xs_abi.data.generators.static_dictionaries import get_rating_grades
from xs_abi.data.schema import create_schema


def test_dwd_customer_rating_in_schema(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_customer_rating").fetchall()}
    assert {"rating_id", "cust_id", "product_type", "grade", "score",
            "model_name", "model_version", "rated_at",
            "effective_date", "expire_date"} <= cols
    cols2 = {r[0] for r in con.execute("DESCRIBE dim_rating_grade").fetchall()}
    assert {"product_type", "grade", "score_min", "score_max",
            "limit_multiplier", "apr_discount"} <= cols2
    con.close()


def test_get_rating_grades_returns_3x4():
    df = get_rating_grades()
    assert len(df) == 12
    assert set(df["product_type"]) == {"CC", "CL", "AUTO"}
    assert set(df["grade"]) == {"A", "B", "C", "D"}
    # 每个产品都有 4 个 grade
    for p in ("CC", "CL", "AUTO"):
        sub = df[df["product_type"] == p]
        assert set(sub["grade"]) == {"A", "B", "C", "D"}


def test_gen_customer_rating_unique_per_cust_product():
    """同一 (cust_id, product_type) 在同一时间点只有一条 effective rating
    （expire_date IS NULL 的行）."""
    applies = pd.DataFrame({
        "apply_id":     [f"A{i:03d}" for i in range(20)],
        "cust_id":      [f"C{i//4:03d}" for i in range(20)],   # 5 个客户
        "product_type": ["CC", "CL", "AUTO", "CC"] * 5,
        "apply_status": ["APPROVED"] * 20,
        "apply_date":   [pd.Timestamp("2025-01-01") + pd.Timedelta(days=i) for i in range(20)],
    })
    scores = pd.DataFrame({
        "apply_id": applies["apply_id"],
        "score": [700] * 20,
        "model_name": ["model_v2"] * 20,
        "model_version": ["2.0"] * 20,
    })
    snapshot = pd.DataFrame()
    rng = np.random.default_rng(42)
    df = gen_customer_rating(applies, scores, snapshot, rng)

    # 一个客户在一个产品上只有 1 条 active（expire_date IS NULL）
    active = df[df["expire_date"].isna()]
    assert active.duplicated(["cust_id", "product_type"]).sum() == 0


def test_gen_customer_rating_grade_matches_dim(tmp_path):
    """生成的 grade 必须与 score 在 dim_rating_grade 区间一致."""
    grades_df = get_rating_grades()
    applies = pd.DataFrame({
        "apply_id":     ["A001", "A002"],
        "cust_id":      ["C001", "C002"],
        "product_type": ["CC", "AUTO"],
        "apply_status": ["APPROVED", "APPROVED"],
        "apply_date":   [pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-01")],
    })
    scores = pd.DataFrame({
        "apply_id": ["A001", "A002"],
        "score": [800, 600],   # CC 800 → A; AUTO 600 → D（按 dim 区间）
        "model_name": ["model_v2", "model_v2"],
        "model_version": ["2.0", "2.0"],
    })
    rng = np.random.default_rng(0)
    df = gen_customer_rating(applies, scores, pd.DataFrame(), rng)
    initial = df[df["score"].isin([800, 600])]
    a001 = initial[initial.cust_id == "C001"].iloc[0]
    a002 = initial[initial.cust_id == "C002"].iloc[0]
    assert a001["grade"] == "A"   # CC 800 ∈ [750, 850]
    assert a002["grade"] == "D"   # AUTO 600 ∈ [300, 619]


def test_build_emits_customer_rating(tmp_path):
    out = tmp_path / "test.duckdb"
    from xs_abi.data.build import build
    build(Path("semantic/config/seed.yml"), out, seed=42)
    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dwd_customer_rating").fetchone()[0]
    # 50K applies × ~70% APPROVED ≈ 35K，per (cust, product) 唯一 → 远少于 35K
    # 加上 30% 重评 → 约 1.3 倍
    assert 5000 < n < 60000, f"customer_rating 行数: {n}"
    # 每个 grade 都有数据
    grades = {r[0] for r in con.execute(
        "SELECT DISTINCT grade FROM dwd_customer_rating"
    ).fetchall()}
    assert grades >= {"A", "B", "C", "D"}
    # rating_id 唯一
    dup = con.execute(
        "SELECT rating_id, COUNT(*) FROM dwd_customer_rating "
        "GROUP BY rating_id HAVING COUNT(*) > 1"
    ).fetchall()
    assert dup == []
    con.close()
