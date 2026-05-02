"""dwd_fraud_detection 单测."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from xs_abi.data.schema import ALL_TABLES, create_schema
from xs_abi.data.generators.fraud_detection import gen_fraud_detection
from xs_abi.data.generators.static_dictionaries import get_fraud_types


def test_dwd_fraud_detection_in_schema(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_fraud_detection").fetchall()}
    assert {"apply_id", "fraud_score", "fraud_type", "is_flagged", "detection_date"} <= cols
    cols2 = {r[0] for r in con.execute("DESCRIBE dim_fraud_type").fetchall()}
    assert {"fraud_type", "fraud_desc", "category", "severity"} <= cols2
    con.close()


def test_dim_fraud_type_dict_returns_all_types():
    df = get_fraud_types()
    assert len(df) >= 6
    assert "DEVICE_REUSE" in df["fraud_type"].values


def test_gen_fraud_detection_distribution():
    applies = pd.DataFrame({
        "apply_id": [f"A{i:05d}" for i in range(2000)],
        "apply_date": [pd.Timestamp("2025-01-01")] * 2000,
    })
    rng = np.random.default_rng(42)
    df = gen_fraud_detection(applies, rng)

    assert len(df) == 2000
    assert df["fraud_score"].between(0, 1).all()
    flagged_pct = df["is_flagged"].mean()
    assert 0.02 <= flagged_pct <= 0.10, f"flagged% = {flagged_pct:.3f}, expected ~5%"
    # is_flagged 等价 score >= 0.2 (Beta(0.5,9) 95th pct ≈ 0.197)
    assert (df.loc[df["is_flagged"], "fraud_score"] >= 0.2).all()
    assert (df.loc[~df["is_flagged"], "fraud_score"] < 0.2).all()
    # flagged 才有 fraud_type
    assert df.loc[~df["is_flagged"], "fraud_type"].isna().all()
    assert df.loc[df["is_flagged"], "fraud_type"].notna().all()


def test_build_emits_fraud_detection_rows(tmp_path):
    out = tmp_path / "test.duckdb"
    from xs_abi.data.build import build
    build(Path("semantic/config/seed.yml"), out, seed=42)
    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dwd_fraud_detection").fetchone()[0]
    assert n > 40_000  # 50K applies
    flagged_n = con.execute(
        "SELECT COUNT(*) FROM dwd_fraud_detection WHERE is_flagged"
    ).fetchone()[0]
    assert 1500 < flagged_n < 5500  # ~5% of 50K
    type_n = con.execute("SELECT COUNT(*) FROM dim_fraud_type").fetchone()[0]
    assert type_n == 7
    con.close()
