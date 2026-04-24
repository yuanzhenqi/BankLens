from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from xs_abi.data.config import load_config
from xs_abi.data.generators.customers import gen_customers
from xs_abi.data.generators.tags import gen_customer_tags
from xs_abi.data.generators.products import gen_products


def test_gen_customers_shape():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    df = gen_customers(cfg, rng)
    assert len(df) == cfg.customer_count
    assert set(df.columns) == {
        "cust_id", "age", "gender", "city", "province",
        "income_level", "credit_score_bin", "register_date",
    }
    assert df["cust_id"].is_unique


def test_gen_customer_tags_multiple_per_customer():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    tags = gen_customer_tags(customers, cfg, rng)
    # 每客户在每个 tag_group 里有一个 tag
    groups = tags.groupby("cust_id")["tag_group"].nunique()
    assert (groups == len(cfg.customer.tags)).all()


def test_gen_products():
    cfg = load_config(Path("semantic/config/seed.yml"))
    df = gen_products(cfg)
    assert len(df) == 3
    assert set(df["product_type"]) == {"CC", "CL", "AUTO"}


def test_customers_deterministic_with_seed():
    cfg = load_config(Path("semantic/config/seed.yml"))
    df1 = gen_customers(cfg, np.random.default_rng(42))
    df2 = gen_customers(cfg, np.random.default_rng(42))
    pd.testing.assert_frame_equal(df1, df2)


def test_gen_customers_different_seed_different_output():
    """不同种子必须产出不同数据."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    df1 = gen_customers(cfg, np.random.default_rng(42))
    df2 = gen_customers(cfg, np.random.default_rng(43))
    assert not df1.equals(df2)


def test_gen_customers_age_distribution_plausible():
    """age 均值应落在 config 均值 ±4 岁内（n=10k, std=8, clipped）."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    df = gen_customers(cfg, np.random.default_rng(42))
    assert 28 <= df["age"].mean() <= 36
    assert df["age"].min() >= 18 and df["age"].max() <= 70


def test_gen_customers_all_cities_covered():
    """10k 客户应覆盖 config 里的所有 city 条目."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    df = gen_customers(cfg, np.random.default_rng(42))
    expected = {c[0] for c in cfg.customer.cities}
    assert set(df["city"]) == expected


def test_gen_customers_city_province_mapping_preserved():
    """city 与 province 必须配对一致（同一 city 不应对应多个 province）."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    df = gen_customers(cfg, np.random.default_rng(42))
    assert (df.groupby("city")["province"].nunique() == 1).all()


def test_gen_customer_tags_effective_date_not_before_register():
    """每个 tag 的 effective_date 必须 >= 客户 register_date."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    tags = gen_customer_tags(customers, cfg, rng)
    merged = tags.merge(
        customers[["cust_id", "register_date"]], on="cust_id"
    )
    assert (merged["effective_date"] >= merged["register_date"]).all()


def test_gen_applies_shape_and_temporal():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    assert len(applies) == cfg.apply_count
    assert applies["apply_id"].is_unique
    assert set(applies["product_type"]).issubset({"CC", "CL", "AUTO"})
    assert set(applies["channel"]).issubset({"branch", "app", "third_party"})
    # 审批通过率 ≈ 20%
    approval = (applies["apply_status"] == "APPROVED").mean()
    assert 0.17 < approval < 0.23
    # Q4 申请量应高于 Q2
    applies["month"] = pd.to_datetime(applies["apply_date"]).dt.month
    q4 = applies[applies["month"].isin([10, 11, 12])].shape[0]
    q2 = applies[applies["month"].isin([4, 5, 6])].shape[0]
    assert q4 > q2
