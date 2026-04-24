from __future__ import annotations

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


def test_build_deterministic(tmp_path: Path):
    cfg_path = Path("semantic/config/seed.yml")
    out1 = tmp_path / "a.duckdb"
    out2 = tmp_path / "b.duckdb"
    build(config_path=cfg_path, output_path=out1, seed=42)
    build(config_path=cfg_path, output_path=out2, seed=42)
    con1 = duckdb.connect(str(out1), read_only=True)
    con2 = duckdb.connect(str(out2), read_only=True)
    c1 = con1.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    c2 = con2.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    assert c1 == c2
    con1.close()
    con2.close()
