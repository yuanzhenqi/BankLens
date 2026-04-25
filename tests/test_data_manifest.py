from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
import yaml

from xs_abi.data.build import build
from xs_abi.data.manifest import generate_manifest


@pytest.fixture(scope="module")
def built_db(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("manifest") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_manifest_has_required_sections(built_db: Path, tmp_path: Path):
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    assert data["seed"] == 42
    assert "data_version" in data
    assert "generated_at" in data
    assert "known_values" in data
    assert len(data["known_values"]) >= 20


def test_manifest_m3_rate_matches_actual(built_db: Path, tmp_path: Path):
    """Manifest 写入的 expected_value 必须等于在 DuckDB 重算的实际值."""
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    m3_entries = [kv for kv in data["known_values"] if kv["metric"] == "overdue_rate_m3"]
    assert len(m3_entries) >= 3, "应至少有 3 条 M3+ 切片记录"

    # 抽一条用 SQL 复算
    entry = m3_entries[0]
    con = duckdb.connect(str(built_db), read_only=True)
    where = f"stat_date = DATE '{entry['filters']['stat_date']}' AND loan_status IN ('NORMAL', 'OVERDUE')"
    if "product_type" in entry["filters"]:
        where += f" AND product_type = '{entry['filters']['product_type']}'"
    sql = f"""
        SELECT
            SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
            / NULLIF(SUM(principal_balance), 0) AS r
        FROM dws_loan_daily_snapshot
        WHERE {where}
    """
    actual = con.execute(sql).fetchone()[0] or 0.0
    con.close()
    assert abs(actual - entry["expected_value"]) <= entry["tolerance"]


def test_manifest_includes_all_metrics_categories(built_db: Path, tmp_path: Path):
    """Manifest 至少覆盖 6 类指标."""
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    metrics = {kv["metric"] for kv in data["known_values"]}
    expected = {
        "overdue_rate_m3",
        "new_loan_amount",
        "principal_balance",
        "approval_rate",
        "model_v2_ks",
        "collection_recovery_rate",
    }
    assert expected.issubset(metrics), f"missing: {expected - metrics}"


import math


def test_manifest_every_entry_has_required_keys(built_db: Path, tmp_path: Path):
    """所有 known_values 条目必须有 4 个 key."""
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    required = {"metric", "filters", "expected_value", "tolerance"}
    for kv in data["known_values"]:
        assert set(kv.keys()) == required, f"entry malformed: {kv}"
        assert kv["tolerance"] > 0
        assert math.isfinite(kv["expected_value"])


def test_manifest_generated_at_is_iso_format(built_db: Path, tmp_path: Path):
    """generated_at 必须是 ISO-8601 时间戳."""
    from datetime import datetime
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    parsed = datetime.fromisoformat(data["generated_at"])
    assert parsed.year >= 2026


def test_manifest_invalid_entry_rejected_by_schema(tmp_path: Path):
    """Pydantic schema 应在内部 validate 时拦截非法条目."""
    from xs_abi.data.manifest import Manifest
    from pydantic import ValidationError
    bad = {
        "data_version": "1.0.0",
        "seed": 42,
        "generated_at": "2026-04-25T00:00:00+00:00",
        "known_values": [
            {"metric": "x", "filters": {}, "expected_value": 0.5},  # 缺 tolerance
        ],
    }
    with pytest.raises(ValidationError):
        Manifest.model_validate(bad)


def test_manifest_negative_tolerance_rejected(tmp_path: Path):
    """tolerance 必须 > 0."""
    from xs_abi.data.manifest import ManifestEntry
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ManifestEntry(metric="x", filters={}, expected_value=0.5, tolerance=-0.001)
