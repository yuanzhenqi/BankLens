from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from xs_abi.semantic.loader import load_directory
from xs_abi.semantic.lint import LintError, lint


def test_lint_passes_on_valid(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    errors = lint(layer)
    assert errors == []


def test_lint_detects_synonym_conflict(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    # 添加第二个 metric 共享同义词
    src["metrics"].append({
        "name": "other_metric",
        "label": "其他",
        "synonyms": ["M3逾期率"],  # 冲突！
        "type": "simple",
        "sql": "COUNT(1)",
        "datasource": "dws_loan_daily_snapshot",
        "format": "number",
        "certified": True,
        "version": "1.0",
    })
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("同义词冲突" in e.message for e in errors)


def test_lint_detects_unknown_datasource_in_metric(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["metrics"][0]["numerator"]["datasource"] = "nonexistent_table"
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("datasource" in e.message and "nonexistent_table" in e.message for e in errors)


def test_lint_detects_unknown_dimension_in_valid_dimensions(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["metrics"][0]["valid_dimensions"] = ["nonexistent_dim"]
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("nonexistent_dim" in e.message for e in errors)
