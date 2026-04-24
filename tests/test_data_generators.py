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
