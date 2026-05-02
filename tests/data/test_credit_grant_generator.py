"""dwd_credit_grant schema + generator 单测."""
import duckdb
import pytest

from xs_abi.data.schema import ALL_TABLES, create_schema


def test_dwd_credit_grant_in_all_tables():
    assert "dwd_credit_grant" in ALL_TABLES


def test_dwd_credit_grant_create_schema(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_credit_grant").fetchall()}
    expected = {"grant_id", "cust_id", "product_type", "credit_limit",
                "used_amount", "grant_date", "expire_date", "status"}
    assert cols >= expected
    con.close()
