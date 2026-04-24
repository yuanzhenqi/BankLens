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


def test_gen_applies_apply_date_within_config_range():
    """所有申请日期必须在 cfg.date_start 和 cfg.date_end 之间."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    assert applies["apply_date"].min() >= cfg.date_start
    assert applies["apply_date"].max() <= cfg.date_end


def test_gen_applies_amount_median_by_product_realistic():
    """产品特定金额分布：AUTO 远高于 CL，CL 远高于 CC."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    med = applies.groupby("product_type")["apply_amount"].median()
    assert med["CC"] < med["CL"] < med["AUTO"]
    # 数量级检验：AUTO 应至少是 CC 的 5 倍
    assert med["AUTO"] > 5 * med["CC"]


def test_gen_applies_customer_coverage_high():
    """50k 申请在 10k 客户上随机分配，应覆盖 >95% 客户."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    coverage = applies["cust_id"].nunique() / cfg.customer_count
    assert coverage > 0.95


def test_gen_applies_product_weights_approximately_match():
    """产品分布应大致匹配 [CC 0.4, CL 0.5, AUTO 0.1]."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    dist = applies["product_type"].value_counts(normalize=True)
    assert 0.37 < dist["CC"] < 0.43
    assert 0.47 < dist["CL"] < 0.53
    assert 0.07 < dist["AUTO"] < 0.13


def test_gen_scores_all_bins_present():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.scores import gen_scores
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, cfg, rng)
    assert len(scores) == len(applies)
    # score_bin 应均匀分布
    bin_counts = scores["score_bin"].value_counts()
    assert set(bin_counts.index) == {0, 1, 2, 3, 4}


def test_gen_features_has_psi_drift():
    from xs_abi.data.generators.scores import gen_scores
    from xs_abi.data.generators.features import gen_features
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    features = gen_features(applies, customers, cfg, rng)
    # age 变量：对比 2025-08 vs 2025-10 均值
    age = features[features["feature_name"] == "age"].copy()
    age["apply_date"] = pd.to_datetime(age["apply_date"])
    aug = age[age["apply_date"].dt.to_period("M") == "2025-08"]["feature_value"].mean()
    oct_ = age[age["apply_date"].dt.to_period("M") == "2025-10"]["feature_value"].mean()
    assert oct_ < aug - 0.5  # 漂移后均值下降 ≥ 0.5 岁


def test_gen_scores_monotonic_mean_by_bin():
    """分档均值应随 bin 递增（因为阈值递增）."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.scores import gen_scores
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, cfg, rng)
    means = scores.groupby("score_bin")["score"].mean().sort_index()
    assert list(means.values) == sorted(means.values)


def test_gen_decisions_rule_hit_non_empty():
    """每个 decision row 应至少命中 1 条规则, 不能全空."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.scores import gen_scores
    from xs_abi.data.generators.decisions import gen_decisions
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, cfg, rng)
    decisions = gen_decisions(applies, scores, rng)
    assert (decisions["rule_hit"].str.len() > 0).all()
    assert len(decisions) == len(applies)


def test_gen_features_three_per_apply():
    """每个 apply 应产出恰好 3 条 feature row."""
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.features import gen_features
    applies = gen_applies(customers, cfg, rng)
    features = gen_features(applies, customers, cfg, rng)
    assert len(features) == 3 * len(applies)
    assert set(features["feature_name"]) == {"age", "credit_score_bin", "income_level_num"}
