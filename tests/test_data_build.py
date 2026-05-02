from __future__ import annotations

import hashlib
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.build import build


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    """Build once, reuse across this module's tests (build takes ~5-10s)."""
    out = tmp_path_factory.mktemp("build") / "test.duckdb"
    build(config_path=Path("semantic/config/seed.yml"), output_path=out, seed=42)
    return out


def test_build_creates_duckdb_with_all_tables(built_db: Path):
    assert built_db.exists()
    con = duckdb.connect(str(built_db), read_only=True)
    from xs_abi.data.schema import ALL_TABLES
    for t in ALL_TABLES:
        cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        assert cnt > 0, f"表 {t} 为空"
    con.close()


def _table_content_hash(con: duckdb.DuckDBPyConnection, table: str) -> str:
    """Hash 表内容（列排序后的 CSV md5），用于 deterministic 对比."""
    df = con.execute(f"SELECT * FROM {table}").fetchdf()
    df = df.sort_values(df.columns.tolist()).reset_index(drop=True)
    return hashlib.md5(df.to_csv(index=False).encode()).hexdigest()


def test_build_deterministic_across_all_tables(tmp_path: Path):
    """同 seed + 同 config 必须产出完全相同的所有 13 张表内容."""
    cfg_path = Path("semantic/config/seed.yml")
    out1 = tmp_path / "a.duckdb"
    out2 = tmp_path / "b.duckdb"
    build(config_path=cfg_path, output_path=out1, seed=42)
    build(config_path=cfg_path, output_path=out2, seed=42)
    con1 = duckdb.connect(str(out1), read_only=True)
    con2 = duckdb.connect(str(out2), read_only=True)
    from xs_abi.data.schema import ALL_TABLES
    for t in ALL_TABLES:
        h1 = _table_content_hash(con1, t)
        h2 = _table_content_hash(con2, t)
        assert h1 == h2, f"table {t} diverged: {h1} != {h2}"
    con1.close()
    con2.close()


def test_build_seed_override_changes_output(tmp_path: Path):
    """不同 seed 必须产出不同 dim_customer 内容."""
    cfg_path = Path("semantic/config/seed.yml")
    out1 = tmp_path / "seed42.duckdb"
    out2 = tmp_path / "seed7.duckdb"
    build(config_path=cfg_path, output_path=out1, seed=42)
    build(config_path=cfg_path, output_path=out2, seed=7)
    con1 = duckdb.connect(str(out1), read_only=True)
    con2 = duckdb.connect(str(out2), read_only=True)
    h1 = _table_content_hash(con1, "dim_customer")
    h2 = _table_content_hash(con2, "dim_customer")
    assert h1 != h2, "seed override was ignored: same dim_customer hash for seed 42 vs 7"
    con1.close()
    con2.close()


def test_cli_data_build_command(tmp_path: Path):
    """xs-abi data build 命令能正常执行，退出 0，产出有效 duckdb 文件."""
    from typer.testing import CliRunner
    from xs_abi.cli import app
    out = tmp_path / "cli_test.duckdb"
    runner = CliRunner()
    result = runner.invoke(app, [
        "data", "build",
        "--config", "semantic/config/seed.yml",
        "--output", str(out),
        "--seed", "42",
    ])
    assert result.exit_code == 0, result.output
    assert out.exists()
    # 确认产出的 DuckDB 有 18 张表 + 6 dwm views = 24 objects
    con = duckdb.connect(str(out), read_only=True)
    rows = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main'"
    ).fetchone()[0]
    con.close()
    assert rows == 24
