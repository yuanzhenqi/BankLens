"""共享 SQL builder."""
from __future__ import annotations

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import (
    MetricSpec,
    UnsupportedDimensions,
    build_sql,
)


def _spec_overdue() -> MetricSpec:
    """fixture：用于测试 builder 的可代表性 spec（loan 表 ratio 类）."""
    return MetricSpec(
        name="overdue_rate_m3",
        table="dws_loan_daily_snapshot",
        agg_expr=(
            "SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)"
            " / NULLIF(SUM(principal_balance), 0)"
        ),
        default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
        time_col="stat_date",
        valid_filter_keys=("product_type", "channel", "region"),
        valid_dimensions=("product_type", "channel", "region"),
    )


def test_metric_spec_is_frozen_dataclass():
    spec = _spec_overdue()
    with pytest.raises(Exception):  # FrozenInstanceError 或 AttributeError 都算
        spec.name = "x"


def test_unsupported_dimensions_is_exception():
    e = UnsupportedDimensions("test")
    assert isinstance(e, Exception)
    assert str(e) == "test"


def test_scalar_no_dims_no_time():
    """没维度没时间 → 单纯聚合."""
    spec = _spec_overdue()
    intent = ParsedIntent(metrics=["overdue_rate_m3"])
    sql = build_sql(spec, intent)
    assert "SELECT SUM(CASE" in sql
    assert "AS overdue_rate_m3" in sql
    assert "FROM dws_loan_daily_snapshot" in sql
    assert "loan_status IN ('NORMAL', 'OVERDUE')" in sql
    assert "GROUP BY" not in sql
    assert "WHERE" in sql  # default_where 还是会进 WHERE


def test_scalar_with_single_date_filter():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "stat_date = DATE '2026-03-31'" in sql
    assert "BETWEEN" not in sql
    assert "GROUP BY" not in sql


def test_scalar_with_date_range_filter():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "stat_date BETWEEN DATE '2026-01-01' AND DATE '2026-03-31'" in sql
    assert "GROUP BY" not in sql


def test_scalar_with_business_filter():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "product_type = 'CL'" in sql


def test_unsupported_filter_raises():
    spec = _spec_overdue()
    intent = ParsedIntent(metrics=["overdue_rate_m3"], filters={"age_group": "30-40"})
    with pytest.raises(UnsupportedDimensions) as exc:
        build_sql(spec, intent)
    assert "age_group" in str(exc.value)


def test_granularity_month_adds_group_by():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "strftime(stat_date, '%Y-%m') AS month" in sql
    assert "GROUP BY month" in sql
    assert "ORDER BY month" in sql


def test_granularity_quarter_uses_extract():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="quarter",
        time_range={"start": "2025-01-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "EXTRACT(QUARTER FROM stat_date)" in sql
    assert "AS quarter" in sql
    assert "GROUP BY quarter" in sql


def test_categorical_dimension_adds_select_and_group_by():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "SELECT product_type" in sql
    assert "GROUP BY product_type" in sql


def test_two_dim_crossing_time_x_categorical():
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        dimensions=["channel"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "month" in sql
    assert "channel" in sql
    assert "GROUP BY month, channel" in sql
    assert "ORDER BY month, channel" in sql


def test_unsupported_dimension_raises():
    spec = _spec_overdue()
    intent = ParsedIntent(metrics=["overdue_rate_m3"], dimensions=["age_group"])
    with pytest.raises(UnsupportedDimensions) as exc:
        build_sql(spec, intent)
    assert "age_group" in str(exc.value)


def test_filter_wins_over_dimension_same_column():
    """filter product_type=CL + dimensions=[product_type] → filter 赢，不 GROUP BY."""
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"product_type": "CL"},
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "product_type = 'CL'" in sql
    assert "GROUP BY" not in sql  # 没 group by，因为 dimension 被忽略


def test_dimension_equals_time_col_skipped():
    """dimensions=['stat_date'] 不应该加 GROUP BY stat_date（已被 granularity 处理）."""
    spec = _spec_overdue()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        dimensions=["stat_date"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "GROUP BY month" in sql
    # 不能两次 GROUP BY 时间相关
    assert sql.count("stat_date") <= sql.count("BETWEEN") + 1  # WHERE 用一次


def test_custom_time_col():
    """time_col 不为 stat_date（new_loan_amount 用 disbursement_date）."""
    spec = MetricSpec(
        name="new_loan_amount",
        table="dws_loan_daily_snapshot",
        agg_expr="SUM(loan_amount)",
        default_where=("stat_date = disbursement_date",),
        time_col="disbursement_date",
        valid_filter_keys=("product_type",),
    )
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        granularity="month",
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = build_sql(spec, intent)
    assert "strftime(disbursement_date, '%Y-%m') AS month" in sql
    assert "disbursement_date BETWEEN DATE '2026-01-01' AND DATE '2026-03-31'" in sql
    assert "stat_date = disbursement_date" in sql  # default_where 仍在


# ===== Phase 4a P0-2: SQL filter 注入白名单 =====

from types import MappingProxyType


def _spec_with_whitelist() -> MetricSpec:
    return MetricSpec(
        name="overdue_rate_m3",
        table="dws_loan_daily_snapshot",
        agg_expr="SUM(principal_balance)",
        default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
        time_col="stat_date",
        valid_filter_keys=("product_type", "channel", "model_name"),
        valid_dimensions=(),
        valid_filter_values=MappingProxyType({
            "product_type": frozenset({"CC", "CL", "AUTO"}),
            "channel": frozenset({"app", "branch", "third_party"}),
            # model_name 未列入 → 走 _SAFE_VALUE_RE 兜底
        }),
    )


def test_filter_value_in_whitelist_passes():
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"], filters={"product_type": "CL"},
    )
    sql = build_sql(spec, intent)
    assert "product_type = 'CL'" in sql


def test_filter_value_not_in_whitelist_raises():
    """枚举值之外（含拼写错）一律拒."""
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"], filters={"product_type": "XYZ"},
    )
    with pytest.raises(UnsupportedDimensions) as exc:
        build_sql(spec, intent)
    assert "XYZ" in str(exc.value)


def test_filter_value_blocks_sql_injection_via_whitelist():
    """经典注入字符串，必须被白名单拦下."""
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"product_type": "CL' OR 1=1 --"},
    )
    with pytest.raises(UnsupportedDimensions):
        build_sql(spec, intent)


def test_unconstrained_filter_value_passes_safe_charset():
    """没在 valid_filter_values 列出的 key（如 model_name）走 _SAFE_VALUE_RE 兜底."""
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"], filters={"model_name": "model_v2"},
    )
    sql = build_sql(spec, intent)
    assert "model_name = 'model_v2'" in sql


def test_unconstrained_filter_value_blocks_unsafe_chars():
    """没白名单的 key 也得防注入字符（' ; SQL 关键字 等）."""
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"model_name": "v2'; DROP TABLE users; --"},
    )
    with pytest.raises(UnsupportedDimensions) as exc:
        build_sql(spec, intent)
    assert "unsafe characters" in str(exc.value)


def test_time_range_blocks_injection():
    """time_range start/end 必须 ISO YYYY-MM-DD."""
    spec = _spec_with_whitelist()
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        time_range={"start": "2026-03-31'; DROP TABLE x; --", "end": "2026-03-31"},
    )
    with pytest.raises(UnsupportedDimensions) as exc:
        build_sql(spec, intent)
    assert "ISO" in str(exc.value)


def test_chinese_region_value_passes_explicit_whitelist():
    """region 是中文，必须显式 whitelist；不能依赖 _SAFE_VALUE_RE（只允许 ASCII）."""
    from xs_abi.data.metrics._values import LOAN_FILTER_VALUES
    spec = MetricSpec(
        name="overdue_rate_m3", table="t", agg_expr="SUM(x)",
        time_col="stat_date",
        valid_filter_keys=("region",),
        valid_filter_values=LOAN_FILTER_VALUES,
    )
    intent = ParsedIntent(metrics=["overdue_rate_m3"], filters={"region": "华东"})
    sql = build_sql(spec, intent)
    assert "region = '华东'" in sql
