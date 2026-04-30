"""_vintage_builder build_vintage_sql 单测：SQL 字符串结构验证（不连 DuckDB）."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql


def test_basic_no_segment_dim():
    """无客群拆 → segment 列填 'all'，无 GROUP BY segment."""
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = build_vintage_sql(spec, intent)
    assert "FROM dws_loan_daily_snapshot" in sql
    assert "DATE_TRUNC('month', " in sql and "disbursement_date" in sql
    assert "max_dpd_in_mob >= 30" in sql
    assert "AGE(" in sql and "stat_date" in sql and "disbursement_date" in sql
    # 6 列输出（lower-case 检查）
    s = sql.lower()
    for col in ("cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"):
        assert col in s, f"missing column: {col}"
    # 无客群 dim 时 segment = 'all'
    assert "'all'" in s


def test_with_segment_dim_channel():
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = build_vintage_sql(spec, intent)
    assert "channel" in sql
    # 无 join dim_customer (channel 在 loan 表自带)
    assert "dim_customer" not in sql or "JOIN dim_customer" not in sql.upper().replace("JOIN  ", "JOIN ")


def test_with_segment_dim_income_level_via_join():
    """income_level 在 dim_customer 表，需要 join."""
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["income_level"],
    )
    sql = build_vintage_sql(spec, intent)
    assert "income_level" in sql
    assert "dim_customer" in sql  # JOIN 进来


def test_threshold_propagates():
    """K=1 / K=7 / K=30 都正确出现在 CASE WHEN."""
    for k in (1, 7, 30):
        spec = VintageSpec(name=f"vintage_d{k}plus_rate", dpd_threshold=k)
        intent = ParsedIntent(metrics=[spec.name])
        sql = build_vintage_sql(spec, intent)
        assert f"max_dpd_in_mob >= {k}" in sql


def test_unsupported_segment_dim_raises():
    """非白名单 segment dim → UnsupportedDimensions."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["age_bin"],  # 不在白名单
    )
    with pytest.raises(UnsupportedDimensions):
        build_vintage_sql(spec, intent)


def test_mob_range_clause_present():
    """SQL 限定 MOB 0-24 范围."""
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = build_vintage_sql(spec, intent)
    assert "BETWEEN 0 AND 24" in sql


def test_cohort_loans_groups_by_segment_when_dim_set():
    """Bug 1 regression: cohort_loans CTE 必须 GROUP BY segment 当 segment_dim 设置.

    新 builder 用 DISTINCT loan_id pattern：内层 SELECT DISTINCT 含 channel AS segment alias，
    外层 GROUP BY segment（alias）。仍然按 (cohort, segment) 分组。
    """
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = build_vintage_sql(spec, intent)
    cl_section = sql.split("cohort_loans AS (")[1].split("\nSELECT\n    led.cohort")[0]
    # GROUP BY 必须含 segment（alias from DISTINCT loan_id pattern）
    assert "GROUP BY cohort, segment" in cl_section
    # 内层 DISTINCT loan_id 子查询必须 ref channel（segment 来源）
    assert "channel" in cl_section
    # JOIN 段必须按 cohort + segment 双键
    join_clause = sql.split("LEFT JOIN cohort_loans")[1].split("\n")[0]
    assert "cl.segment" in join_clause and "led.segment" in join_clause


def test_mixed_invalid_dim_raises():
    """Bug 2 regression: 混合 valid + invalid dim list 必须报错（不能只看第一个）."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel", "age_bin"],  # channel valid, age_bin invalid
    )
    with pytest.raises(UnsupportedDimensions, match="age_bin"):
        build_vintage_sql(spec, intent)


def test_multi_segment_dim_raises():
    """IMP-1 regression: 多个 valid segment dim → UnsupportedDimensions（不静默丢弃 dimensions[1:]）."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel", "product_type"],  # 都 valid，但多 dim
    )
    with pytest.raises(UnsupportedDimensions, match="多 segment"):
        build_vintage_sql(spec, intent)


def test_dpd_rate_invariant_no_segment(db_path=Path("duckdb/xs_abi.duckdb")):
    """实跑验证 dpd_rate 在 [0, 1] 区间（CRITICAL-1 regression）."""
    import duckdb
    if not db_path.exists():
        pytest.skip(f"{db_path} 不存在")
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = build_vintage_sql(spec, intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates), \
        f"dpd_rate 越界: max={max(rates):.4f}, min={min(rates):.4f}"
    # 至少一些 cell 有 dpd > 0
    assert any(r > 0 for r in rates), "所有 dpd_rate=0，造数侧可能没逾期"


def test_dpd_rate_invariant_with_channel_segment(db_path=Path("duckdb/xs_abi.duckdb")):
    """分客群拆 segment 时仍 0 ≤ dpd_rate ≤ 1."""
    import duckdb
    if not db_path.exists():
        pytest.skip(f"{db_path} 不存在")
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = build_vintage_sql(spec, intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    rates = [r[3] for r in rows if r[3] is not None]
    assert all(0.0 <= r <= 1.0 for r in rates), \
        f"dpd_rate 越界 (channel segment): max={max(rates):.4f}"
