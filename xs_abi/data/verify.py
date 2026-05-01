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
            # vintage_* metric 输出全表多行 [cohort, mob, segment, dpd_rate, ...]，
            # 需从 manifest filters 取 cohort/mob 单 cell 比对.
            if metric.startswith("vintage_"):
                cohort_target = filters.get("cohort")
                mob_target = filters.get("mob")
                if cohort_target is None or mob_target is None:
                    result.failed += 1
                    result.failures.append(
                        f"{metric}: vintage entry 必须含 cohort + mob filters，实际 {filters}"
                    )
                    continue
                try:
                    # vintage builder 不接受 cohort/mob 作 filter — 跑全表后筛 cell
                    sql = METRIC_SQL[metric]({})
                    all_rows = con.execute(sql).fetchall()
                except (duckdb.Error, KeyError) as e:
                    result.failed += 1
                    result.failures.append(f"{metric} {filters}: SQL error {e}")
                    continue
                actual_cell = next(
                    (r[3] for r in all_rows
                     if r[0].strftime("%Y-%m-%d") == cohort_target
                     and int(r[1]) == int(mob_target)
                     and r[2] == "all"),
                    None,
                )
                if actual_cell is None:
                    result.failed += 1
                    result.failures.append(
                        f"{metric}: cell not found cohort={cohort_target} mob={mob_target} segment=all"
                    )
                    continue
                actual = float(actual_cell)
                expected = float(kv.expected_value)
                tol = float(kv.tolerance)
                if abs(actual - expected) <= tol:
                    result.passed += 1
                else:
                    result.failed += 1
                    result.failures.append(
                        f"{metric} {filters}: expected {expected}±{tol}, actual {actual}"
                    )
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
