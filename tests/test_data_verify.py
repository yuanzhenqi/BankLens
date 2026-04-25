from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from xs_abi.data.build import build
from xs_abi.data.manifest import generate_manifest
from xs_abi.data.verify import VerifyResult, run_verification


@pytest.fixture(scope="module")
def full_db(tmp_path_factory) -> tuple[Path, Path]:
    """Build DB + manifest once, reuse across tests."""
    base = tmp_path_factory.mktemp("verify")
    out = base / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    manifest = base / "manifest.yml"
    generate_manifest(out, manifest, 42)
    return out, manifest


def test_verify_all_pass(full_db: tuple[Path, Path]):
    db, manifest = full_db
    result: VerifyResult = run_verification(db, manifest)
    assert result.total >= 20
    assert result.failed == 0, f"失败项: {result.failures}"


def test_verify_detects_tolerance_violation(full_db: tuple[Path, Path], tmp_path: Path):
    db, manifest = full_db
    data = yaml.safe_load(manifest.read_text())
    data["known_values"][0]["expected_value"] = 999.0
    data["known_values"][0]["tolerance"] = 0.001
    bad = tmp_path / "bad.yml"
    bad.write_text(yaml.safe_dump(data))
    result = run_verification(db, bad)
    assert result.failed >= 1


def test_verify_detects_unknown_metric(full_db: tuple[Path, Path], tmp_path: Path):
    """未知 metric 名应被 verify 标记为 failed (而非 skip)."""
    db, manifest = full_db
    data = yaml.safe_load(manifest.read_text())
    data["known_values"].append({
        "metric": "ghost_metric_42",
        "filters": {"x": "y"},
        "expected_value": 0.0,
        "tolerance": 0.001,
    })
    bad = tmp_path / "with_ghost.yml"
    bad.write_text(yaml.safe_dump(data))
    result = run_verification(db, bad)
    assert any("ghost_metric_42" in f for f in result.failures)


def test_verify_result_counts_consistent(full_db: tuple[Path, Path]):
    """passed + failed == total 永远成立."""
    db, manifest = full_db
    result = run_verification(db, manifest)
    assert result.passed + result.failed == result.total
