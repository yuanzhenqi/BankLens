"""dwd_reject_reason 单测."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from xs_abi.data.generators.reject_reason import gen_reject_reason
from xs_abi.data.generators.static_dictionaries import get_reject_reasons
from xs_abi.data.schema import create_schema


def test_dwd_reject_reason_in_schema(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_reject_reason").fetchall()}
    assert {"apply_id", "reason_code", "sub_reason", "reject_date"} <= cols
    cols2 = {r[0] for r in con.execute("DESCRIBE dim_reject_reason").fetchall()}
    assert {"reason_code", "reason_desc", "category", "severity", "effective_date"} <= cols2
    con.close()


def test_dim_reject_reason_dict():
    df = get_reject_reasons()
    assert len(df) == 12
    assert "RR_FRAUD" in df["reason_code"].values


def test_gen_reject_reason_only_rejected():
    applies = pd.DataFrame({
        "apply_id":     ["A1", "A2", "A3", "A4"],
        "apply_status": ["APPROVED", "REJECTED", "REJECTED", "PENDING"],
        "apply_date":   [pd.Timestamp("2025-01-01")] * 4,
    })
    fraud = pd.DataFrame({
        "apply_id":   ["A1", "A2", "A3", "A4"],
        "is_flagged": [False, True, False, False],
    })
    rng = np.random.default_rng(0)
    df = gen_reject_reason(applies, fraud, rng)
    assert len(df) == 2  # 仅 REJECTED 的两个
    assert set(df["apply_id"]) == {"A2", "A3"}
    a2 = df[df["apply_id"] == "A2"].iloc[0]
    assert a2["reason_code"] == "RR_FRAUD"


def test_build_emits_reject_reason_rows(tmp_path):
    out = tmp_path / "test.duckdb"
    from xs_abi.data.build import build
    build(Path("semantic/config/seed.yml"), out, seed=42)
    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dwd_reject_reason").fetchone()[0]
    # 50K applies × ~70-80% rejected = ~35-40K
    assert 30000 < n < 45000
    # FK 完整性：每个 reason_code 都在 dim 中
    orphan = con.execute("""
        SELECT COUNT(*) FROM dwd_reject_reason r
        WHERE NOT EXISTS (SELECT 1 FROM dim_reject_reason d WHERE d.reason_code=r.reason_code)
    """).fetchone()[0]
    assert orphan == 0
    # RR_FRAUD 应只出现在 fraud-flagged 的 apply 上
    fraud_consistency = con.execute("""
        SELECT COUNT(*) FROM dwd_reject_reason r
        JOIN dwd_fraud_detection f USING (apply_id)
        WHERE r.reason_code = 'RR_FRAUD' AND NOT f.is_flagged
    """).fetchone()[0]
    assert fraud_consistency == 0
    con.close()
