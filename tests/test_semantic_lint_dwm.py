"""Phase 4f dwm lint 规则单测."""
from pathlib import Path

import pytest

from xs_abi.data.views import ViewMeta, ViewField, load_registry
from xs_abi.semantic.loader import load_directory
from xs_abi.semantic.lint import (
    LintError,
    check_dwm_datasource_registered,
    check_view_file_exists,
    check_dwm_field_consistency,
)


@pytest.fixture(scope="module")
def layer():
    return load_directory(Path("semantic/models"))


@pytest.fixture(scope="module")
def registry():
    return load_registry(Path("semantic/views/_registry.yml"))


def test_dwm_datasource_registered_passes_for_real_layer(layer, registry):
    errors = check_dwm_datasource_registered(layer, registry)
    assert errors == [], f"非空错误: {errors}"


def test_dwm_datasource_registered_catches_unknown(layer, registry):
    """伪造一个 metric 用未登记 datasource → 应报错."""
    from xs_abi.semantic.models import Metric
    fake = Metric(
        name="fake_metric",
        label="假",
        type="simple",
        sql="SUM(x)",
        datasource="dwm_does_not_exist",
        certified=True,
        version="1.0",
    )
    layer.domains[0].metrics.append(fake)
    try:
        errors = check_dwm_datasource_registered(layer, registry)
        assert any("dwm_does_not_exist" in str(e) for e in errors)
    finally:
        layer.domains[0].metrics.pop()


def test_view_file_exists_passes(registry):
    errors = check_view_file_exists(registry, Path("semantic/views"))
    assert errors == [], f"非空错误: {errors}"


def test_view_file_exists_catches_missing(tmp_path):
    fake_view = ViewMeta(name="dwm_fake", source="dwm_fake.sql")
    errors = check_view_file_exists([fake_view], tmp_path)
    assert any("dwm_fake.sql" in str(e) for e in errors)


def test_dwm_field_consistency_passes(layer, registry):
    errors = check_dwm_field_consistency(layer, registry)
    assert errors == [], f"非空错误: {errors}"
