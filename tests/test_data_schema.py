from __future__ import annotations

from pathlib import Path

import duckdb

from xs_abi.data.schema import ALL_TABLES, create_schema


def test_create_schema_creates_all_tables(tmp_duckdb: Path):
    con = duckdb.connect(str(tmp_duckdb))
    create_schema(con)
    rows = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()
    names = {r[0] for r in rows}
    assert set(ALL_TABLES) == names
    con.close()


def test_all_tables_has_12_entries():
    assert len(ALL_TABLES) == 12


def test_tables_are_empty_after_create(tmp_duckdb: Path):
    con = duckdb.connect(str(tmp_duckdb))
    create_schema(con)
    for t in ALL_TABLES:
        cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        assert cnt == 0
    con.close()


def test_create_schema_is_idempotent(tmp_duckdb: Path):
    """Calling create_schema twice must not raise (CREATE TABLE IF NOT EXISTS)."""
    con = duckdb.connect(str(tmp_duckdb))
    create_schema(con)
    create_schema(con)  # second call should be no-op
    # Still has exactly 12 tables, not 24
    rows = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()
    assert len({r[0] for r in rows}) == len(ALL_TABLES)
    con.close()
