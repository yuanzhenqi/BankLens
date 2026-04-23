from __future__ import annotations

from pathlib import Path

import pytest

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


def test_all_metric_names(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    assert layer.all_metric_names() == ["overdue_rate_m3"]


def test_invalid_yaml_raises(tmp_path: Path):
    bad = tmp_path / "bad.yml"
    bad.write_text("domain: asset\nowner: x\nversion: 1.0\n")  # 缺 description 等必填
    with pytest.raises(Exception):
        load_directory(bad)
