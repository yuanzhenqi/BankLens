"""Ground Truth Manifest 回归验证."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import yaml

from xs_abi.data.manifest import Manifest
from xs_abi.data.metric_sql import METRIC_SQL


@dataclass
class VerifyResult:
    total: int = 0
    passed: int = 0
    failed: int = 0
    failures: list[str] = field(default_factory=list)


def run_verification(db_path: Path, manifest_path: Path) -> VerifyResult:
    raw = yaml.safe_load(Path(manifest_path).read_text())
    manifest = Manifest.model_validate(raw)
    con = duckdb.connect(str(db_path), read_only=True)
    result = VerifyResult()
    try:
        for kv in manifest.known_values:
            result.total += 1
            metric = kv.metric
            filters = kv.filters
            if metric not in METRIC_SQL:
                result.failed += 1
                result.failures.append(f"未知 metric: {metric} (filters={filters})")
                continue
            try:
                sql = METRIC_SQL[metric](filters)
                row = con.execute(sql).fetchone()
                actual = float(row[0]) if row and row[0] is not None else 0.0
            except (duckdb.Error, KeyError) as e:
                result.failed += 1
                result.failures.append(f"{metric} {filters}: SQL error {e}")
                continue
            expected = float(kv.expected_value)
            tol = float(kv.tolerance)
            if abs(actual - expected) <= tol:
                result.passed += 1
            else:
                result.failed += 1
                result.failures.append(
                    f"{metric} {filters}: expected {expected}±{tol}, actual {actual}"
                )
    finally:
        con.close()
    return result
