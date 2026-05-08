from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from xs_abi.semantic.loader import SemanticLayer, load_directory


def test_load_single_file(fixtures_dir: Path):
    domain = load_directory(fixtures_dir / "valid_asset_quality.yml").domains[0]
    assert domain.domain == "asset_quality"
    assert len(domain.metrics) == 1
    assert domain.metrics[0].name == "overdue_rate_m3"


def test_load_directory(tmp_path: Path, fixtures_dir: Path):
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    src = (fixtures_dir / "valid_asset_quality.yml").read_text()
    (models_dir / "asset_quality.yml").write_text(src)

    layer = load_directory(models_dir)
    assert isinstance(layer, SemanticLayer)
    assert len(layer.domains) == 1


def test_get_metric_by_name(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    m = layer.get_metric("overdue_rate_m3")
    assert m is not None
    assert m.label == "M3+ 逾期率"
    assert layer.get_metric("nonexistent") is None


def test_get_dimension_by_name(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    dim = layer.get_dimension("product_type")
    assert dim is not None
    assert dim.label == "产品类型"
    assert layer.get_dimension("nonexistent") is None


def test_all_metric_names(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    assert layer.all_metric_names() == ["overdue_rate_m3"]


def test_load_directory_aggregates_multiple_domains(tmp_path: Path, fixtures_dir: Path):
    """Multiple YAML files should aggregate into a SemanticLayer with deterministic ordering."""
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    base = (fixtures_dir / "valid_asset_quality.yml").read_text()
    (models_dir / "a_domain.yml").write_text(base)
    # 第二个域：把 domain 名字改一下
    second = base.replace("domain: asset_quality", "domain: asset_quality_v2")
    (models_dir / "b_domain.yml").write_text(second)

    layer = load_directory(models_dir)
    assert len(layer.domains) == 2
    # 按文件名排序：a_ 在 b_ 之前
    assert layer.domains[0].domain == "asset_quality"
    assert layer.domains[1].domain == "asset_quality_v2"


def test_invalid_yaml_raises(tmp_path: Path):
    bad = tmp_path / "bad.yml"
    bad.write_text("domain: asset\nowner: x\nversion: 1.0\n")  # 缺 description 等必填
    with pytest.raises(ValidationError):
        load_directory(bad)


def test_load_real_asset_quality():
    from xs_abi.semantic.loader import load_directory
    layer = load_directory(Path("semantic/models"))
    names = layer.all_metric_names()
    assert set(names) == {
        "overdue_rate_m3", "new_loan_amount", "principal_balance",
        "approval_rate", "collection_recovery_rate",
        "overdue_rate_m1", "avg_loan_amount",
        "customer_count", "new_customer_count",
        "reject_rate", "apply_count", "strategy_hit_rate",
        "model_ks", "model_psi", "model_auc",
        "collection_case_count",
        "vintage_d1plus_rate", "vintage_d7plus_rate", "vintage_d30plus_rate",
        "disbursement_customer_count", "first_disbursement_customer_count",
        "fpd_d1_count", "fpd_d7_count", "fpd_d30_count",
        "fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate",
        "current_overdue_count", "overdue_balance",
        "credit_grant_amount", "credit_grant_count", "credit_utilization",
        # Phase 4g M1a: 反欺诈
        "fraud_detection_count", "fraud_block_rate", "fraud_score_avg",
        # Phase 4g M1b: 拒绝原因
        "reject_reason_count",
        # Phase 4g M2c: 授信链路 closure
        "credit_rule_hit_count", "credit_rule_coverage_rate",
        "customer_rating_count", "customer_rating_distribution",
        # Phase 4g M3: 元数据字典 metrics
        "feature_count", "model_active_count",
        # Phase 4g M4: 多模型决策占比
        "model_decision_share",
    }
    m3 = layer.get_metric("overdue_rate_m3")
    assert "不良率" in [a.term for a in m3.ambiguity_flags]
    # 契约校验：所有 metric 必须显式声明 owner/certified/version（governance 字段）
    # certified 在 schema 上无默认值，缺失会在 YAML 加载时直接 ValidationError，不会进到这里
    for d in layer.domains:
        for m in d.metrics:
            assert m.owner and isinstance(m.certified, bool) and m.version, f"{m.name} 缺治理字段"
    # Phase 4f M3: new_loan_amount migrated to dwm_disbursement — no default_filters needed
    assert layer.get_metric("new_loan_amount").default_filters == []
    # region 维度声明存在（lint 前置检查）
    assert layer.get_dimension("region") is not None
    # Phase 4f M3: approval_rate 迁移到 dwm_application，时间维度用 apply_month
    assert "apply_month" in layer.get_metric("approval_rate").valid_dimensions
