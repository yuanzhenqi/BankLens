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


def test_lint_detects_unknown_datasource_in_dimension(tmp_path: Path, fixtures_dir: Path):
    """REF003 — dimension.source.datasource 不存在."""
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["dimensions"][0]["source"]["datasource"] = "nonexistent_table"
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any(e.code == "REF003" for e in errors), [str(e) for e in errors]


def test_lint_detects_unknown_field_in_dimension(tmp_path: Path, fixtures_dir: Path):
    """REF004 — dimension.source.field 不在 datasource 的 fields 里."""
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["dimensions"][0]["source"]["field"] = "nonexistent_field"
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any(e.code == "REF004" for e in errors), [str(e) for e in errors]


def test_lint_detects_duplicate_metric_names(tmp_path: Path, fixtures_dir: Path):
    """NAME001 — 两个同名 metric 必须被检出."""
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    # 复制第一个 metric 但改成不同的 synonyms 避免 SYN001 噪音
    dup = dict(src["metrics"][0])
    dup = {**dup, "synonyms": ["独立的同义词"]}
    dup["label"] = "重名指标"
    src["metrics"].append(dup)
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any(e.code == "NAME001" for e in errors), [str(e) for e in errors]


def test_cli_lint_success_on_valid_fixture(fixtures_dir: Path):
    """CLI smoke：对 valid fixture 应该 exit 0 + OK 输出."""
    from typer.testing import CliRunner
    from xs_abi.cli import app
    runner = CliRunner()
    result = runner.invoke(app, ["schema", "lint", "--path", str(fixtures_dir / "valid_asset_quality.yml")])
    assert result.exit_code == 0, result.output
    assert "OK:" in result.output
    assert "无 lint 错误" in result.output


def test_cli_lint_failure_on_broken_yaml(tmp_path: Path, fixtures_dir: Path):
    """CLI smoke：对故意写错的 yaml 应该 exit 1 + 红字错误."""
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["metrics"][0]["numerator"]["datasource"] = "ghost_table"
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))

    from typer.testing import CliRunner
    from xs_abi.cli import app
    runner = CliRunner()
    result = runner.invoke(app, ["schema", "lint", "--path", str(p)])
    assert result.exit_code == 1, result.output
    assert "REF001" in result.output
    assert "ghost_table" in result.output
