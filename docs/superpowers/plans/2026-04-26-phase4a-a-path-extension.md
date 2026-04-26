# Phase 4a (A 路径扩展) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 Phase 3 的 SQL Composer A 路径从单一 scalar 模板升级到支持时间序列 + 1 个分类维度 + 二维交叉，覆盖 6 个治理 metric；不支持的组合自动降级 C 路径。

**Architecture:** 在 `xs_abi/data/metrics/` 新建一个 per-metric 子包，每个 metric 一个 ~10 LOC 模块 + 共享 `_build_sql` helper（~80 LOC）。`xs_abi/data/metric_sql.py` 改为 compat shim，manifest/verify 接口零改动。orchestrator 的 composer 节点捕 `UnsupportedDimensions` 异常并降级到 C 路径调 LLM。viz_picker 加 multi-line / stacked-bar 规则覆盖二维交叉结果集。

**Tech Stack:** 已有 (DuckDB / Pydantic v2 / LangGraph 1.1 / NiceGUI / pytest)。本期不引入新依赖。

**Out of Scope（推到 Phase 4 后续子阶段）：** Validator/Refiner（4b）、Golden SQL/Benchmark（4c）、Clarifier/Value Linker（4d）、metric 扩到 12-15（4e）、任意 N 维通用 SQL builder（被 L2 拒绝）。

**验收标准：**
- `pytest -v` 全绿（185 现有 + ~45 新 ≈ ~230 tests）
- `pytest -m llm_real` 5 cassette 全绿（A 路径返回 multi-line / bar，但仍 path=A）
- `tests/test_data_verify.py` 全绿（manifest 比对值不漂移）
- 浏览器输入 "近 3 个月放款情况" → 3 行 line chart（不再单 KPI）
- "渠道级 M3+ 趋势" → multi-line（channel × month）
- "在贷余额按产品类型拆" → bar chart（3 行）
- 不支持组合（如 region for approval_rate） → orchestrator 降级到 C 路径，前端"未治理"徽标显示

---

## File Structure

```
xs_abi/data/
├── metric_sql.py                    # MODIFY: 简化为 compat shim (~30 LOC)
└── metrics/                         # NEW
    ├── __init__.py                  # NEW: 导出 COMPOSERS dict
    ├── _builder.py                  # NEW: MetricSpec + build_sql + UnsupportedDimensions (~100 LOC)
    ├── overdue_rate_m3.py           # NEW
    ├── principal_balance.py         # NEW
    ├── new_loan_amount.py           # NEW
    ├── approval_rate.py             # NEW
    ├── model_v2_ks.py               # NEW
    └── collection_recovery_rate.py  # NEW

xs_abi/agents/
├── sql_composer.py                  # MODIFY: compose_a 改 dispatch
├── orchestrator.py                  # MODIFY: composer 节点捕 UnsupportedDimensions
└── viz_picker.py                    # MODIFY: 加 multi-line / stacked-bar 规则

xs_abi/app/
└── api.py                           # MODIFY: _get_vector_store 加 yml-mtime 检测

tests/
├── test_data_metrics_builder.py     # NEW (~15 tests)
├── test_data_metrics_overdue_rate_m3.py     # NEW (~4 tests)
├── test_data_metrics_principal_balance.py   # NEW (~4 tests)
├── test_data_metrics_new_loan_amount.py     # NEW (~4 tests)
├── test_data_metrics_approval_rate.py       # NEW (~3 tests)
├── test_data_metrics_model_v2_ks.py         # NEW (~3 tests)
├── test_data_metrics_collection_recovery_rate.py   # NEW (~3 tests)
├── test_data_metrics_compat.py      # NEW (~6 tests, manifest/verify shim 兼容)
├── test_agents_orchestrator.py      # MODIFY: +2 降级测试
├── test_agents_viz_picker.py        # MODIFY: +4 multi-line/stacked-bar
├── test_app_api_phase3.py           # 不变（回归保护）
└── test_data_verify.py              # 不变（回归保护）
```

---

## Task 1: Builder 骨架（MetricSpec + UnsupportedDimensions + 空 build_sql 占位）

**Files:**
- Create: `xs_abi/data/metrics/__init__.py`
- Create: `xs_abi/data/metrics/_builder.py`
- Create: `tests/test_data_metrics_builder.py`

- [ ] **Step 1: 写第一个失败测试**

`tests/test_data_metrics_builder.py`：

```python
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
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_data_metrics_builder.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/data/metrics/__init__.py`**

```python
"""Phase 4a: per-metric SQL composer 子包.

每个 metric 一个模块，导出 compose(intent: ParsedIntent) -> str.
共享 _builder 提供 MetricSpec + build_sql 拼装逻辑.
"""
```

（Step 5 会重新编辑这个文件加 COMPOSERS dict。）

- [ ] **Step 4: 写 `xs_abi/data/metrics/_builder.py`（骨架）**

```python
"""共享 SQL builder：MetricSpec 数据类 + build_sql 函数 + UnsupportedDimensions 异常."""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.agents.state import ParsedIntent


class UnsupportedDimensions(Exception):
    """metric 不支持 intent 要求的维度组合 — orchestrator 捕获后降级 C 路径."""


@dataclass(frozen=True)
class MetricSpec:
    """一个 metric 的声明式描述：表名 + 聚合表达式 + 维度白名单."""
    name: str
    table: str
    agg_expr: str
    default_where: tuple[str, ...] = ()
    time_col: str = "stat_date"
    valid_filter_keys: tuple[str, ...] = ()
    valid_dimensions: tuple[str, ...] = ()


def build_sql(spec: MetricSpec, intent: ParsedIntent) -> str:
    """共享 SQL 拼装：处理 granularity + dimensions + filters + time_range.

    Step 5+ 会逐步实现各分支。本步先返回占位 SQL 让骨架测试通过.
    """
    return f"SELECT 1 AS {spec.name}"
```

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_data_metrics_builder.py -v`
Expected: PASS（2/2）。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/data/metrics/ tests/test_data_metrics_builder.py
git commit -m "feat(metrics): add MetricSpec + UnsupportedDimensions skeleton"
```

---

## Task 2: build_sql 实现（scalar / time_range / filter / dimensions / 异常）

**Files:**
- Modify: `xs_abi/data/metrics/_builder.py`
- Modify: `tests/test_data_metrics_builder.py`

- [ ] **Step 1: 在 `tests/test_data_metrics_builder.py` 末尾追加 13 个 builder 测试**

```python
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
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_data_metrics_builder.py -v`
Expected: 12 / 13 个新测试 FAIL（占位 build_sql 只返 `SELECT 1 AS x`），2 个旧的（spec/exception）PASS。

- [ ] **Step 3: 完整实现 `xs_abi/data/metrics/_builder.py`**

整个文件覆盖为：

```python
"""共享 SQL builder：MetricSpec 数据类 + build_sql 函数 + UnsupportedDimensions 异常."""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.agents.state import ParsedIntent


class UnsupportedDimensions(Exception):
    """metric 不支持 intent 要求的维度组合 — orchestrator 捕获后降级 C 路径."""


@dataclass(frozen=True)
class MetricSpec:
    """一个 metric 的声明式描述：表名 + 聚合表达式 + 维度白名单."""
    name: str
    table: str
    agg_expr: str
    default_where: tuple[str, ...] = ()
    time_col: str = "stat_date"
    valid_filter_keys: tuple[str, ...] = ()
    valid_dimensions: tuple[str, ...] = ()


def build_sql(spec: MetricSpec, intent: ParsedIntent) -> str:
    """共享 SQL 拼装：处理 granularity + dimensions + filters + time_range."""
    selects: list[str] = []
    group_cols: list[str] = []

    # 1. granularity 时间维度
    if intent.granularity == "month":
        selects.append(f"strftime({spec.time_col}, '%Y-%m') AS month")
        group_cols.append("month")
    elif intent.granularity == "quarter":
        selects.append(
            f"strftime({spec.time_col}, '%Y') || '-Q' || "
            f"CAST(EXTRACT(QUARTER FROM {spec.time_col}) AS VARCHAR) AS quarter"
        )
        group_cols.append("quarter")

    # 2. 分类维度 (filter 赢，dim 同列时跳过；时间列已由 granularity 处理)
    used_filter_keys = set(intent.filters.keys())
    for dim in intent.dimensions:
        if dim == spec.time_col or dim == "stat_date":
            continue
        if dim in used_filter_keys:
            continue
        if dim not in spec.valid_dimensions:
            raise UnsupportedDimensions(
                f"{spec.name} 不支持按 {dim} 拆分（valid_dimensions={spec.valid_dimensions}）"
            )
        selects.append(dim)
        group_cols.append(dim)

    # 3. 主聚合表达式
    selects.append(f"{spec.agg_expr} AS {spec.name}")

    # 4. WHERE 业务 filter（时间相关一律走 time_range / granularity，不在这里）
    wheres = list(spec.default_where)
    for k, v in intent.filters.items():
        if k not in spec.valid_filter_keys:
            raise UnsupportedDimensions(
                f"{spec.name} 不支持过滤 {k}（valid_filter_keys={spec.valid_filter_keys}）"
            )
        wheres.append(f"{k} = '{v}'")

    # 5. 时间区间
    if intent.time_range:
        start = intent.time_range.get("start")
        end = intent.time_range.get("end")
        if start and end:
            if start == end:
                wheres.append(f"{spec.time_col} = DATE '{start}'")
            else:
                wheres.append(
                    f"{spec.time_col} BETWEEN DATE '{start}' AND DATE '{end}'"
                )

    # 6. 拼装
    sql = f"SELECT {', '.join(selects)}\nFROM {spec.table}"
    if wheres:
        sql += "\nWHERE " + "\n  AND ".join(wheres)
    if group_cols:
        sql += f"\nGROUP BY {', '.join(group_cols)}"
        sql += f"\nORDER BY {', '.join(group_cols)}"
    return sql
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_data_metrics_builder.py -v`
Expected: PASS（15/15）。

- [ ] **Step 5: 跑 DuckDB 实跑校验（手动 sanity check，不进 commit）**

Run:
```bash
source .venv/bin/activate && python -c "
from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
import duckdb

spec = MetricSpec(
    name='overdue_rate_m3',
    table='dws_loan_daily_snapshot',
    agg_expr='SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END) / NULLIF(SUM(principal_balance), 0)',
    default_where=(\"loan_status IN ('NORMAL', 'OVERDUE')\",),
    time_col='stat_date',
    valid_filter_keys=('product_type', 'channel'),
    valid_dimensions=('product_type', 'channel'),
)
intent = ParsedIntent(
    metrics=['overdue_rate_m3'],
    granularity='quarter',
    time_range={'start': '2025-01-01', 'end': '2026-03-31'},
)
sql = build_sql(spec, intent)
print('SQL:')
print(sql)
print()
print('Result:')
with duckdb.connect('duckdb/xs_abi.duckdb', read_only=True) as con:
    print(con.execute(sql).fetchdf())
"
```

Expected: 5 行（5 个 quarter）真实跑通，无异常。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/data/metrics/_builder.py tests/test_data_metrics_builder.py
git commit -m "feat(metrics): implement build_sql with granularity/dim/filter/time_range"
```

---

## Task 3: per-metric 模块（loan 系：3 个）

**Files:**
- Create: `xs_abi/data/metrics/overdue_rate_m3.py`
- Create: `xs_abi/data/metrics/principal_balance.py`
- Create: `xs_abi/data/metrics/new_loan_amount.py`
- Create: `tests/test_data_metrics_overdue_rate_m3.py`
- Create: `tests/test_data_metrics_principal_balance.py`
- Create: `tests/test_data_metrics_new_loan_amount.py`

- [ ] **Step 1: 写 3 个失败测试文件**

`tests/test_data_metrics_overdue_rate_m3.py`：

```python
"""overdue_rate_m3 metric composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.overdue_rate_m3 import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_filters(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "overdue_days >= 90" in sql
    assert "product_type = 'CL'" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_month_trend(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 12  # 12 个月
    months = [r[0] for r in rows]
    assert months == sorted(months)  # ORDER BY month


def test_dimension_split_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        dimensions=["channel"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 至少 2 个 channel


def test_two_dim_month_x_product(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        granularity="month",
        dimensions=["product_type"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 12  # 至少 12 月 × ≥1 产品
    assert len(rows[0]) == 3  # month, product_type, value
```

`tests/test_data_metrics_principal_balance.py`：

```python
"""principal_balance metric composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.principal_balance import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "SUM(principal_balance)" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] > 0


def test_dimension_by_product_type(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 多个 product
    assert all(r[1] > 0 for r in rows)


def test_quarter_trend(db_path):
    intent = ParsedIntent(
        metrics=["principal_balance"],
        granularity="quarter",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "EXTRACT(QUARTER" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1  # 至少 1 个季度（季末当日快照）


def test_unsupported_filter_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(metrics=["principal_balance"], filters={"unknown": "x"})
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
```

`tests/test_data_metrics_new_loan_amount.py`：

```python
"""new_loan_amount metric composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.new_loan_amount import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_for_one_month(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "SUM(loan_amount)" in sql
    assert "stat_date = disbursement_date" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] > 0


def test_three_month_trend(db_path):
    """这就是用户问的 '近 3 个月放款情况'."""
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        granularity="month",
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "strftime(disbursement_date, '%Y-%m') AS month" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 3  # 3 个月
    assert all(r[1] > 0 for r in rows)


def test_dim_by_product(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_two_dim_month_x_channel(db_path):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        granularity="month",
        dimensions=["channel"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 3
    assert len(rows[0]) == 3
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_data_metrics_overdue_rate_m3.py tests/test_data_metrics_principal_balance.py tests/test_data_metrics_new_loan_amount.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 3 个 metric 模块**

`xs_abi/data/metrics/overdue_rate_m3.py`：

```python
"""M3+ 逾期率：SUM(逾期 ≥ 90 天的本金) / SUM(总本金)，排除核销."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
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


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

`xs_abi/data/metrics/principal_balance.py`：

```python
"""在贷余额：SUM(本金余额)，排除核销."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="principal_balance",
    table="dws_loan_daily_snapshot",
    agg_expr="SUM(principal_balance)",
    default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
    time_col="stat_date",
    valid_filter_keys=("product_type", "channel", "region"),
    valid_dimensions=("product_type", "channel", "region"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

`xs_abi/data/metrics/new_loan_amount.py`：

```python
"""新增放款金额：SUM(loan_amount) where stat_date = disbursement_date.

注意：time_col 是 disbursement_date，不是 stat_date.
default_where 含 stat_date = disbursement_date 防止重复计数.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="new_loan_amount",
    table="dws_loan_daily_snapshot",
    agg_expr="SUM(loan_amount)",
    default_where=("stat_date = disbursement_date",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region"),
    valid_dimensions=("product_type", "channel", "region"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_data_metrics_overdue_rate_m3.py tests/test_data_metrics_principal_balance.py tests/test_data_metrics_new_loan_amount.py -v`
Expected: PASS（4 + 4 + 4 = 12 个）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/data/metrics/overdue_rate_m3.py xs_abi/data/metrics/principal_balance.py xs_abi/data/metrics/new_loan_amount.py tests/test_data_metrics_overdue_rate_m3.py tests/test_data_metrics_principal_balance.py tests/test_data_metrics_new_loan_amount.py
git commit -m "feat(metrics): add 3 loan-table composers (overdue_rate_m3 / principal_balance / new_loan_amount)"
```

---

## Task 4: per-metric 模块（特殊系：approval_rate / model_v2_ks / collection_recovery_rate）

**Files:**
- Create: `xs_abi/data/metrics/approval_rate.py`
- Create: `xs_abi/data/metrics/model_v2_ks.py`
- Create: `xs_abi/data/metrics/collection_recovery_rate.py`
- Create: `tests/test_data_metrics_approval_rate.py`
- Create: `tests/test_data_metrics_model_v2_ks.py`
- Create: `tests/test_data_metrics_collection_recovery_rate.py`

- [ ] **Step 1: 写 3 个失败测试文件**

`tests/test_data_metrics_approval_rate.py`：

```python
"""approval_rate metric composer (特殊：dwd_loan_apply 表)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.approval_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_for_month(db_path):
    intent = ParsedIntent(
        metrics=["approval_rate"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dwd_loan_apply" in sql
    assert "apply_status='APPROVED'" in sql
    assert "apply_status != 'PENDING'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["approval_rate"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_region_unsupported_for_apply_table(db_path):
    """dwd_loan_apply 没 region 列 — region 在 valid_dimensions 之外."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["approval_rate"],
        dimensions=["region"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    with pytest.raises(UnsupportedDimensions) as exc:
        compose(intent)
    assert "region" in str(exc.value)
```

`tests/test_data_metrics_model_v2_ks.py`：

```python
"""model_v2_ks metric composer (无可拆维度)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_v2_ks import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_filtered_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dws_model_monitor_daily" in sql
    assert "model_name = 'model_v2'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_month_trend(db_path):
    intent = ParsedIntent(
        metrics=["model_v2_ks"],
        granularity="month",
        filters={"model_name": "model_v2"},
        time_range={"start": "2025-10-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1


def test_unsupported_dim_by_channel(db_path):
    """KS 不可拆 channel — valid_dimensions 为空."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(metrics=["model_v2_ks"], dimensions=["channel"])
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
```

`tests/test_data_metrics_collection_recovery_rate.py`：

```python
"""collection_recovery_rate metric composer (特殊：dwd_collection_case)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.collection_recovery_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_stage_filter(db_path):
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"],
        filters={"enter_stage": "M3"},
    )
    sql = compose(intent)
    assert "FROM dwd_collection_case" in sql
    assert "enter_stage = 'M3'" in sql
    assert "exit_reason = 'recovered'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_stage(db_path):
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"],
        dimensions=["enter_stage"],
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # M1/M2/M3 等


def test_unsupported_dim_by_channel(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["collection_recovery_rate"], dimensions=["channel"],
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_data_metrics_approval_rate.py tests/test_data_metrics_model_v2_ks.py tests/test_data_metrics_collection_recovery_rate.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 3 个 metric 模块**

`xs_abi/data/metrics/approval_rate.py`：

```python
"""审批通过率：SUM(APPROVED) / SUM(已结) where 已结 ≠ PENDING.

特殊：用 dwd_loan_apply 表（不是 loan 表），time_col=apply_date，无 region 维度.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="approval_rate",
    table="dwd_loan_apply",
    agg_expr=(
        "SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel"),
    valid_dimensions=("product_type", "channel"),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

`xs_abi/data/metrics/model_v2_ks.py`：

```python
"""模型 v2 KS：AVG(ks)；用户没传 model_name filter 时跨所有模型聚合.

valid_dimensions 为空 — KS 不可按业务维度拆分.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="model_v2_ks",
    table="dws_model_monitor_daily",
    agg_expr="AVG(ks)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=(),  # 不可拆维度
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

`xs_abi/data/metrics/collection_recovery_rate.py`：

```python
"""催收回收率：AVG(exit_reason='recovered' ? 1 : 0)，按 enter_stage 拆分."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql

_SPEC = MetricSpec(
    name="collection_recovery_rate",
    table="dwd_collection_case",
    agg_expr="AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)",
    default_where=(),
    time_col="enter_date",
    valid_filter_keys=("enter_stage",),
    valid_dimensions=("enter_stage",),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_data_metrics_approval_rate.py tests/test_data_metrics_model_v2_ks.py tests/test_data_metrics_collection_recovery_rate.py -v`
Expected: PASS（3 + 3 + 3 = 9）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/data/metrics/approval_rate.py xs_abi/data/metrics/model_v2_ks.py xs_abi/data/metrics/collection_recovery_rate.py tests/test_data_metrics_approval_rate.py tests/test_data_metrics_model_v2_ks.py tests/test_data_metrics_collection_recovery_rate.py
git commit -m "feat(metrics): add 3 special composers (approval_rate / model_v2_ks / collection_recovery_rate)"
```

---

## Task 5: COMPOSERS dispatch + sql_composer.compose_a 重构

**Files:**
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `xs_abi/agents/sql_composer.py`
- Modify: `tests/test_agents_sql_composer.py`

- [ ] **Step 1: 调整 2 个旧 A 路径测试的断言（SQL 文本变了，语义等价）**

旧形态：`strftime(stat_date, '%Y-%m') = '2026-03'`
新形态：`disbursement_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'`

**修改 `tests/test_agents_sql_composer.py::test_compose_a_new_loan_amount_uses_month`**：把 `assert "'2026-03'" in sql` 改成 `assert "BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'" in sql`。

**修改 `tests/test_agents_sql_composer.py::test_compose_a_approval_rate_uses_month`**：把 `assert "'2026-03'" in sql` 改成 `assert "BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'" in sql`。

- [ ] **Step 2: 在 `tests/test_agents_sql_composer.py` 末尾追加新测试（trend / dim 形态）**

```python
# ===== Phase 4a: A 路径扩展 =====


def test_compose_a_overdue_rate_month_trend():
    intent = ParsedIntent(
        metrics=["不良率"],
        granularity="month",
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, rationale = compose_a(intent, linked)
    assert "GROUP BY month" in sql
    assert "AS month" in sql
    assert "A 路径" in rationale


def test_compose_a_principal_balance_dim_split():
    intent = ParsedIntent(
        metrics=["余额"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="principal_balance", confidence=0.9,
                          matched_synonym="余额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "SELECT product_type" in sql
    assert "GROUP BY product_type" in sql


def test_compose_a_two_dim_crossing():
    intent = ParsedIntent(
        metrics=["不良率"],
        granularity="month",
        dimensions=["channel"],
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "GROUP BY month, channel" in sql


def test_compose_a_unsupported_raises_unsupported_dimensions():
    """不支持的维度抛 UnsupportedDimensions（不再 KeyError）."""
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["不良率"], dimensions=["age_group"],
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    with pytest.raises(UnsupportedDimensions):
        compose_a(intent, linked)


def test_compose_a_unknown_metric_raises_keyerror():
    """治理库没有的 metric 仍抛 KeyError（与 Phase 3 一致）."""
    intent = ParsedIntent(metrics=["未知"])
    linked = [LinkedMetric(name="not_in_composers", confidence=0.9,
                          matched_synonym="未知", reason="")]
    with pytest.raises(KeyError):
        compose_a(intent, linked)
```

- [ ] **Step 3: 跑测试确认失败**

```bash
source .venv/bin/activate && pytest tests/test_agents_sql_composer.py -v
```

Expected: 6 个 Phase 3 旧 A 路径测试可能 FAIL（compose_a 实现还是旧的）+ 5 个新测试 FAIL（同上）+ 2 个 C 路径测试 PASS。

- [ ] **Step 4: 写 `xs_abi/data/metrics/__init__.py`**

```python
"""Phase 4a: per-metric SQL composer 子包.

每个 metric 一个模块，导出 compose(intent: ParsedIntent) -> str.
COMPOSERS dict 是 sql_composer.compose_a 的 dispatch 表.
"""
from xs_abi.data.metrics.approval_rate import compose as _approval_rate
from xs_abi.data.metrics.collection_recovery_rate import compose as _collection_recovery_rate
from xs_abi.data.metrics.model_v2_ks import compose as _model_v2_ks
from xs_abi.data.metrics.new_loan_amount import compose as _new_loan_amount
from xs_abi.data.metrics.overdue_rate_m3 import compose as _overdue_rate_m3
from xs_abi.data.metrics.principal_balance import compose as _principal_balance

COMPOSERS = {
    "overdue_rate_m3": _overdue_rate_m3,
    "principal_balance": _principal_balance,
    "new_loan_amount": _new_loan_amount,
    "approval_rate": _approval_rate,
    "model_v2_ks": _model_v2_ks,
    "collection_recovery_rate": _collection_recovery_rate,
}

__all__ = ["COMPOSERS"]
```

- [ ] **Step 5: 重构 `xs_abi/agents/sql_composer.py` 的 compose_a**

整个 `compose_a` 函数 + 它依赖的所有旧 helper（`_compose_overdue_rate_trend`, `_build_filters`, `_today`）替换为：

整个文件 `xs_abi/agents/sql_composer.py` 覆盖：

```python
"""SQL Composer — A 模板路径（dispatch 到 per-metric composers）+ C 自由生成路径（LLM）."""
from __future__ import annotations

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.data.metrics import COMPOSERS
from xs_abi.llm.base import LLMClient


def compose_a(intent: ParsedIntent, linked: list[LinkedMetric]) -> tuple[str, str]:
    """A 路径 — dispatch 到 xs_abi.data.metrics.<name>.compose(intent).

    返回 (sql, rationale).

    抛 KeyError：metric 不在治理库.
    抛 UnsupportedDimensions：维度组合超出 metric 白名单 → 调用方应捕获并降级 C 路径.
    """
    if not linked:
        raise ValueError("compose_a requires at least one LinkedMetric")
    metric_name = linked[0].name
    composer = COMPOSERS[metric_name]  # KeyError if unknown
    sql = composer(intent)
    return sql, f"A 路径 · 模板 {metric_name}"


# ===== Path C =====

class _ComposerCResponse(BaseModel):
    sql: str
    rationale: str


_SCHEMA_DDL = """
-- 贷款日快照（最常用）
CREATE TABLE dws_loan_daily_snapshot (
    loan_id STRING, cust_id STRING, product_type STRING,
    channel STRING, region STRING,
    loan_amount DECIMAL(18,2), principal_balance DECIMAL(18,2),
    overdue_days INT, loan_status STRING,
    stat_date DATE, disbursement_date DATE,
    apr DECIMAL(6,4), term_months INT
);

-- 申请流水
CREATE TABLE dwd_loan_apply (
    apply_id STRING, cust_id STRING, apply_date DATE,
    apply_amount DECIMAL(18,2), product_type STRING,
    channel STRING, apply_status STRING  -- 'APPROVED'/'REJECTED'/'PENDING'
);

-- 模型监控（KS、AUC 等）
CREATE TABLE dws_model_monitor_daily (
    model_name STRING, stat_date DATE, ks DOUBLE, auc DOUBLE
);

-- 催收单
CREATE TABLE dwd_collection_case (
    case_id STRING, loan_id STRING, enter_stage STRING,
    exit_reason STRING, enter_date DATE, exit_date DATE
);
""".strip()


_FEW_SHOT = """
示例 1：
Q: 上个月信用卡放款金额
SQL: SELECT SUM(loan_amount) FROM dws_loan_daily_snapshot
     WHERE stat_date = disbursement_date
       AND product_type = 'CC'
       AND strftime(stat_date, '%Y-%m') = '2026-03';
Rationale: 信用卡 product_type=CC，放款日 = 快照日。

示例 2：
Q: 渠道 X 的审批通过率
SQL: SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0
     / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
     FROM dwd_loan_apply WHERE channel = 'X';
Rationale: 排除 PENDING；通过率 = APPROVED / 已结申请。
""".strip()


async def compose_c(
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """C 路径 — 调 LLM 自由生成 SQL。返回 (sql, rationale)."""
    user_prompt = render_prompt(
        "sql_composer_c",
        schema_ddl=_SCHEMA_DDL,
        user_query=user_query,
        parsed_intent_json=intent.model_dump_json(),
        few_shot_examples=_FEW_SHOT,
    )
    response = await llm.complete_json(
        system="你是 DuckDB SQL 生成器。严格按 JSON schema 输出。",
        user=user_prompt,
        schema=_ComposerCResponse,
        temperature=0.0,
    )
    return response.sql.strip(), f"C 路径 · LLM 生成 — {response.rationale}"
```

注意：旧 Phase 3 的 `_compose_overdue_rate_trend`、`_build_filters`、`_today` 全部移除（被 builder 取代）。

- [ ] **Step 6: 跑全部 sql_composer 测试**

Run: `source .venv/bin/activate && pytest tests/test_agents_sql_composer.py -v`
Expected: PASS（旧 6 + 新 5 + C 路径 2 = 13/13）。

- [ ] **Step 7: 跑全套 metric 相关测试确认未破坏**

Run: `pytest tests/test_data_metrics_*.py tests/test_agents_sql_composer.py -v`
Expected: PASS（builder 15 + 6×3-4 + sql_composer 13 ≈ 50）。

- [ ] **Step 8: 提交**

```bash
git add xs_abi/data/metrics/__init__.py xs_abi/agents/sql_composer.py tests/test_agents_sql_composer.py
git commit -m "refactor(agents): compose_a dispatches to xs_abi.data.metrics.COMPOSERS"
```

---

## Task 6: metric_sql.py compat shim

**Files:**
- Modify: `xs_abi/data/metric_sql.py`
- Create: `tests/test_data_metrics_compat.py`

- [ ] **Step 1: 写测试 `tests/test_data_metrics_compat.py`**

```python
"""验证 metric_sql.METRIC_SQL（compat shim）与 Phase 1 lambda 数值等价.

manifest/verify 必须仍能用此 dict 跑出与之前一样的 expected_value.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from xs_abi.data.metric_sql import METRIC_SQL


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def _scalar_result(db_path: Path, sql: str) -> float | None:
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    if not rows:
        return None
    return rows[0][0]


def test_overdue_rate_m3_with_filters(db_path):
    sql = METRIC_SQL["overdue_rate_m3"]({"stat_date": "2026-03-31", "product_type": "CL"})
    val = _scalar_result(db_path, sql)
    assert val is not None
    assert 0.0 <= val <= 1.0


def test_principal_balance(db_path):
    sql = METRIC_SQL["principal_balance"]({"stat_date": "2026-03-31"})
    val = _scalar_result(db_path, sql)
    assert val is not None and val > 0


def test_new_loan_amount(db_path):
    sql = METRIC_SQL["new_loan_amount"]({"month": "2026-03"})
    val = _scalar_result(db_path, sql)
    assert val is not None and val > 0


def test_approval_rate(db_path):
    sql = METRIC_SQL["approval_rate"]({"month": "2026-03"})
    val = _scalar_result(db_path, sql)
    assert val is not None
    assert 0.0 <= val <= 1.0


def test_model_v2_ks(db_path):
    sql = METRIC_SQL["model_v2_ks"]({"stat_date": "2026-03-31", "model_name": "model_v2"})
    val = _scalar_result(db_path, sql)
    # ks 可能为 None（无数据）也可能 0-1
    assert val is None or 0.0 <= val <= 1.0


def test_collection_recovery_rate(db_path):
    sql = METRIC_SQL["collection_recovery_rate"]({"enter_stage": "M3"})
    val = _scalar_result(db_path, sql)
    assert val is None or 0.0 <= val <= 1.0


def test_february_month_handles_short_month(db_path):
    """shim 必须用 calendar.monthrange，不能用 'YYYY-MM-31' 给 02 月."""
    sql = METRIC_SQL["new_loan_amount"]({"month": "2026-02"})
    # 不抛 ConversionError 即可
    val = _scalar_result(db_path, sql)
    assert val is None or val >= 0
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_data_metrics_compat.py -v`
Expected: 这些测试可能现在已经过（旧 lambda 实现还能用），但跑测试是"确认形态"，下一步替换 metric_sql.py 后还要保过。

- [ ] **Step 3: 改写 `xs_abi/data/metric_sql.py` 为 compat shim**

整个文件覆盖：

```python
"""向后兼容 manifest/verify 的 lambda 字典.

实际 SQL 拼装委托给 xs_abi.data.metrics.COMPOSERS — 单一 SOT.

Phase 4a 之前：每个 metric 在这里写一个 lambda，与 agents 路径用的模板二者
独立维护，approval_rate 修复时不得不改两遍.
Phase 4a 后：单一来源，shim 仅做 filters dict → ParsedIntent 翻译.
"""
from __future__ import annotations

import calendar
from typing import Callable

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS


def _filters_to_intent(name: str, filters: dict) -> ParsedIntent:
    """把 Phase 1 manifest/verify 用的 filters dict 转成 ParsedIntent."""
    business = {
        k: v for k, v in filters.items()
        if k not in ("stat_date", "month")
    }
    tr: dict[str, str] | None = None
    if "stat_date" in filters:
        d = filters["stat_date"]
        tr = {"start": d, "end": d}
    elif "month" in filters:
        m = filters["month"]  # 'YYYY-MM'
        y, mn = m.split("-")
        last = calendar.monthrange(int(y), int(mn))[1]
        tr = {"start": f"{m}-01", "end": f"{m}-{last:02d}"}
    return ParsedIntent(metrics=[name], filters=business, time_range=tr)


def _scalar_sql(name: str, filters: dict) -> str:
    return COMPOSERS[name](_filters_to_intent(name, filters))


METRIC_SQL: dict[str, Callable[[dict], str]] = {
    name: (lambda f, _n=name: _scalar_sql(_n, f))
    for name in COMPOSERS
}
```

- [ ] **Step 4: 跑 compat 测试 + verify 回归**

Run: `pytest tests/test_data_metrics_compat.py tests/test_data_verify.py tests/test_data_manifest.py -v`
Expected: PASS（compat 7 + verify + manifest 全绿）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/data/metric_sql.py tests/test_data_metrics_compat.py
git commit -m "refactor(data): metric_sql.py becomes compat shim over xs_abi.data.metrics"
```

---

## Task 7: orchestrator A → C 降级路由

**Files:**
- Modify: `xs_abi/agents/orchestrator.py`
- Modify: `tests/test_agents_orchestrator.py`

- [ ] **Step 1: 在 `tests/test_agents_orchestrator.py` 末尾追加 2 个降级测试**

```python
# ===== Phase 4a: A → C 降级 =====

@pytest.mark.asyncio
async def test_run_graph_unsupported_dim_falls_back_to_c(store, built_db):
    """A 路径 metric 命中但维度不支持 → 降级到 C 路径调 LLM."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["不良率"], dimensions=["age_group"]),
        _Rerank(selected="overdue_rate_m3", confidence=0.92,
               matched_synonym="不良率", reason=""),
        _CResp(sql="SELECT 1", rationale="不支持的维度，LLM 兜底"),
    ])
    finals = []
    async for u in run_graph("不良率按年龄段拆", db_path=built_db, llm=mock,
                              vector_store=store):
        if u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "C"  # 降级了
    assert finals[0].certified is False


@pytest.mark.asyncio
async def test_run_graph_unknown_metric_still_fatal(store, built_db):
    """linked.name 不在 COMPOSERS（治理库都没有）→ KeyError → execution_error."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["新建指标"]),
        _Rerank(selected="not_in_composers", confidence=0.9,
               matched_synonym="新建指标", reason=""),
    ])
    error_updates = []
    async for u in run_graph("新建指标", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
    assert len(error_updates) >= 1
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_agents_orchestrator.py -v -k "unsupported_dim_falls or unknown_metric_still_fatal"`
Expected: FAIL（orchestrator 还没改，KeyError 和 UnsupportedDimensions 都被外层 try 当成 fatal）。

- [ ] **Step 3: 修改 `xs_abi/agents/orchestrator.py::_make_composer_node`**

定位到 `_make_composer_node`（约 line 60-90），整个函数替换为：

```python
def _make_composer_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        from xs_abi.data.metrics._builder import UnsupportedDimensions
        t0 = time.time()
        try:
            if state.sql_path == "A":
                try:
                    sql, rationale = compose_a(state.parsed_intent, state.linked_metrics)
                except UnsupportedDimensions as e:
                    # 降级 C 路径
                    state.sql_path = "C"
                    sql, rationale = await compose_c(
                        state.parsed_intent, state.user_query, llm,
                    )
                    rationale = f"A 不支持 → 降级 C · {rationale} (原因: {e})"
            else:
                sql, rationale = await compose_c(
                    state.parsed_intent, state.user_query, llm,
                )
            state.generated_sql = sql
            state.composer_rationale = rationale
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration, status="success",
                summary=rationale,
                detail={"sql": sql, "path": state.sql_path,
                        "degraded": "降级" in rationale},
            ))
        except Exception as e:  # noqa: BLE001 — 真实失败（KeyError / C 路径报错 / 等）
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Composer failed: {e}"
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration,
                status="failed", summary=str(e),
            ))
        return state
    return node
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_orchestrator.py -v`
Expected: PASS（4 旧 + 2 新 = 6/6）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/orchestrator.py tests/test_agents_orchestrator.py
git commit -m "feat(orchestrator): catch UnsupportedDimensions and fall back to C path"
```

---

## Task 8: viz_picker multi-line + stacked-bar

**Files:**
- Modify: `xs_abi/agents/viz_picker.py`
- Modify: `tests/test_agents_viz_picker.py`

- [ ] **Step 1: 在 `tests/test_agents_viz_picker.py` 末尾追加 4 个测试**

```python
# ===== Phase 4a: 二维交叉 =====

def test_multi_line_for_time_x_categorical():
    """3 列：第 1 列含时间提示 → multi-line（按第 2 列做 series）."""
    rows = [
        ["2026-01", "CC", 100],
        ["2026-01", "CL", 200],
        ["2026-02", "CC", 110],
        ["2026-02", "CL", 220],
        ["2026-03", "CC", 120],
        ["2026-03", "CL", 250],
    ]
    chart_type, option = pick_viz(["month", "product_type", "amount"], rows, "?")
    assert chart_type == "line"
    assert "series" in option
    assert len(option["series"]) == 2  # CC + CL
    series_names = {s["name"] for s in option["series"]}
    assert series_names == {"CC", "CL"}


def test_stacked_bar_for_two_categoricals():
    """3 列都是分类 → stacked bar（第 1 列 x 轴，第 2 列做 stack）."""
    rows = [
        ["CC", "ONLINE", 100],
        ["CC", "OFFLINE", 50],
        ["CL", "ONLINE", 200],
        ["CL", "OFFLINE", 80],
    ]
    chart_type, option = pick_viz(["product_type", "channel", "amount"], rows, "?")
    assert chart_type == "bar"
    series = option["series"]
    assert all(s.get("stack") == "total" for s in series)
    series_names = {s["name"] for s in series}
    assert series_names == {"ONLINE", "OFFLINE"}


def test_multi_line_too_many_rows_falls_back_to_table():
    """3 列 + 时间，但行数 > 50 → 不画 multi-line。"""
    rows = [[f"2026-01-{i:02d}", "X", i] for i in range(1, 25)] + [
        [f"2026-01-{i:02d}", "Y", i] for i in range(1, 28)
    ]
    chart_type, _ = pick_viz(["date", "category", "value"], rows, "?")
    assert chart_type == "table"


def test_3col_no_time_no_category_match_table():
    """3 列但行数 > 30 → 也走 table。"""
    rows = [[f"a{i}", f"b{i}", i] for i in range(35)]
    chart_type, _ = pick_viz(["c1", "c2", "v"], rows, "?")
    assert chart_type == "table"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_agents_viz_picker.py -v -k "multi_line or stacked_bar or 3col_no_time"`
Expected: FAIL（规则还没加）。

- [ ] **Step 3: 修改 `xs_abi/agents/viz_picker.py` 加规则 + 2 个 option helper**

定位到 `_try_rules`（这个函数处理 1-2 列），在它的最后 `return "table", _table_option(...)` 之前插入新分支；再在文件末尾加两个 option helper。整个文件覆盖：

```python
"""Viz Picker — 规则优先，LLM 兜底.

注意: pick_viz 同时支持同步与异步调用：
- 不传 llm 时同步返回（规则匹配命中场景，覆盖 90%）
- 传 llm 时异步（仅当规则不命中才会真调 LLM）
"""
from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.llm.base import LLMClient


_TIME_HINTS = ("date", "month", "year", "quarter", "时间", "日期", "月")


class _VizResponse(BaseModel):
    chart_type: str
    reason: str = ""


def pick_viz(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient | None = None,
) -> Any:
    """返回 (chart_type, echarts_option)；llm 传入时未命中规则会异步调用."""
    rule_result = _try_rules(columns, rows)
    if rule_result is not None:
        return rule_result

    if llm is None:
        return "table", _table_option(columns, rows)

    return _llm_fallback(columns, rows, user_query, llm)


def _try_rules(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    n_rows = len(rows)
    n_cols = len(columns)
    if n_rows == 0 or n_cols == 0:
        return None
    if n_rows == 1 and n_cols == 1:
        return "kpi", {"value": rows[0][0], "label": columns[0]}
    if n_cols == 2 and n_rows <= 50:
        c0_lower = columns[0].lower()
        if any(h in c0_lower for h in _TIME_HINTS):
            return "line", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "line"}],
            }
        if n_rows <= 10:
            return "bar", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "bar"}],
            }
    # NEW: 二维交叉 (3 列)
    if n_cols == 3:
        c0_lower = columns[0].lower()
        if any(h in c0_lower for h in _TIME_HINTS) and n_rows <= 50:
            return "line", _multi_line_option(columns, rows)
        if n_rows <= 30 and not any(h in c0_lower for h in _TIME_HINTS):
            return "bar", _stacked_bar_option(columns, rows)
    return "table", _table_option(columns, rows)


def _table_option(columns: list[str], rows: list[list]) -> dict:
    return {"columns": columns, "rows": rows}


def _multi_line_option(columns: list[str], rows: list[list]) -> dict:
    """3 列 [time, category, value] → 按 category 分 series 的 line chart."""
    x_vals = sorted({r[0] for r in rows})
    series_keys = sorted({r[1] for r in rows})
    series = [{
        "name": k,
        "type": "line",
        "data": [
            next((r[2] for r in rows if r[0] == x and r[1] == k), None)
            for x in x_vals
        ],
    } for k in series_keys]
    return {
        "xAxis": {"type": "category", "data": x_vals},
        "yAxis": {"type": "value"},
        "legend": {"data": series_keys},
        "series": series,
    }


def _stacked_bar_option(columns: list[str], rows: list[list]) -> dict:
    """3 列 [cat1, cat2, value] → cat1 为 x 轴，cat2 做 stack."""
    x_vals = sorted({r[0] for r in rows})
    stack_keys = sorted({r[1] for r in rows})
    series = [{
        "name": k, "type": "bar", "stack": "total",
        "data": [
            next((r[2] for r in rows if r[0] == x and r[1] == k), 0)
            for x in x_vals
        ],
    } for k in stack_keys]
    return {
        "xAxis": {"type": "category", "data": x_vals},
        "yAxis": {"type": "value"},
        "legend": {"data": stack_keys},
        "series": series,
    }


async def _llm_fallback(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient,
) -> tuple[str, dict]:
    user_prompt = render_prompt(
        "viz_picker",
        user_query=user_query,
        columns_json=json.dumps(columns, ensure_ascii=False),
        rows_preview_json=json.dumps(rows[:5], ensure_ascii=False, default=str),
    )
    resp = await llm.complete_json(
        system="你是数据可视化助手。严格 JSON。",
        user=user_prompt,
        schema=_VizResponse,
        temperature=0.0,
    )
    chart_type = resp.chart_type if resp.chart_type in ("kpi", "line", "bar", "table") else "table"
    return chart_type, _table_option(columns, rows)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_viz_picker.py -v`
Expected: PASS（6 旧 + 4 新 = 10/10）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/viz_picker.py tests/test_agents_viz_picker.py
git commit -m "feat(viz): add multi-line and stacked-bar rules for 2D result sets"
```

---

## Task 9: ChromaDB yml-mtime 自动失效

**Files:**
- Modify: `xs_abi/app/api.py`

- [ ] **Step 1: 修改 `xs_abi/app/api.py::_get_vector_store`**

定位到 `_get_vector_store` 函数（位置：约 line 60-70），整个函数替换为：

```python
def _get_vector_store():
    from xs_abi.llm.vector_store import VectorStore
    store = VectorStore(persist_dir=Path("data/chroma"))

    semantic_dir = Path("semantic/models")
    yml_files = [
        p for p in semantic_dir.glob("*.yml")
        if not p.name.startswith("._")  # 过滤 macOS 资源派生文件
    ]
    if not yml_files:
        return store
    yml_mtime = max(p.stat().st_mtime for p in yml_files)
    stamp = Path("data/chroma/.semantic-mtime")
    needs_reindex = (
        store.count_metrics() == 0
        or not stamp.exists()
        or float(stamp.read_text().strip() or "0") < yml_mtime
    )
    if needs_reindex:
        store.index_semantic_layer(load_directory(semantic_dir))
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(str(yml_mtime))
    return store
```

- [ ] **Step 2: 验证手动 — 改一个 yml 后看是否触发重索引**

Run:
```bash
source .venv/bin/activate && python -c "
from pathlib import Path
import os, time
from xs_abi.app.api import _get_vector_store

# 第一次加载
print('1st call:')
store1 = _get_vector_store()
print(f'  count_metrics={store1.count_metrics()}')
print(f'  stamp exists: {Path(\"data/chroma/.semantic-mtime\").exists()}')

# 假装改了 yml（touch）
yml = Path('semantic/models/asset_quality.yml')
os.utime(yml, (time.time(), time.time()))
print(f'\nafter touch yml:')

print('2nd call:')
store2 = _get_vector_store()
print(f'  count_metrics={store2.count_metrics()}')
print(f'  (应该重索引；从日志看不到但 mtime 已更新)')
"
```

Expected: 第二次调用触发 `index_semantic_layer`，count_metrics 仍 ≥ 4。

- [ ] **Step 3: 跑全套回归确认未破坏**

Run: `pytest tests/test_app_api_phase3.py tests/test_app_e2e.py tests/test_app_api.py -v`
Expected: 全绿。

- [ ] **Step 4: 提交**

```bash
git add xs_abi/app/api.py
git commit -m "feat(app): chromadb auto-reindex when semantic yml mtime changes"
```

---

## Task 10: UAT 重跑 + README + 回归全绿

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/notes/2026-04-25-phase3-uat.md`（仅追加 Phase 4a 验证段）

- [ ] **Step 1: 跑全套测试确认全绿**

Run: `source .venv/bin/activate && pytest tests/ -v`
Expected: ~230 passed, 6 deselected。

- [ ] **Step 2: 重启 web 服务**

```bash
kill $(lsof -ti:8080) 2>/dev/null; sleep 1
source .venv/bin/activate && nohup xs-abi web --port 8080 > /tmp/xs-abi-p4a.log 2>&1 &
echo "PID=$!"
```

- [ ] **Step 3: 浏览器手动 UAT 重跑 5 个关键问句**

| # | 问题 | Phase 3 结果 | Phase 4a 期望 |
|---|---|---|---|
| 1 | 近 3 个月放款情况 | 1 KPI（错）| 3 行 line chart |
| 2 | 渠道级 M3+ 趋势 | 标量（错）| multi-line（channels × months）|
| 3 | 在贷余额按产品类型拆 | 1 KPI（错）| bar chart（≥3 行）|
| 4 | 信用卡 M3+ | KPI ✓ | KPI（不变）|
| 5 | AUTO 客户 30 岁以下占比 | C 路径超时 | C 路径（如果模型够快可能成）|

记录每个问题的实际结果到 UAT 文档。

- [ ] **Step 4: 在 `docs/superpowers/notes/2026-04-25-phase3-uat.md` 末尾追加 Phase 4a 验证段**

```markdown

---

# Phase 4a 验证（2026-04-26 之后）

## 重跑 5 个关键问句

| # | 问题 | Phase 3 结果 | Phase 4a 实测 | 备注 |
|---|---|---|---|---|
| 1 | 近 3 个月放款情况 | 1 KPI ❌ | <填写> | <填写> |
| 2 | 渠道级 M3+ 趋势 | 标量 ❌ | <填写> | <填写> |
| 3 | 在贷余额按产品类型拆 | 1 KPI ❌ | <填写> | <填写> |
| 4 | 信用卡 M3+（回归）| KPI ✓ | <填写> | 应不变 |
| 5 | AUTO 客户 30 岁以下占比 | C 超时 | <填写> | C 路径无变化 |

## A → C 降级验证

测试问题："不良率按年龄段拆"

预期：
- Planner 解 metric=不良率 dimensions=[age_group]
- Entity Linker 命中 overdue_rate_m3 → A 路径
- Composer A 抛 UnsupportedDimensions → 降级 C 路径
- 前端显示"未治理"徽标

实测：<填写>

## 验收

- [ ] 用户问 "近 3 个月放款情况" 看到趋势 line chart（不再 1 KPI）
- [ ] 至少 5 / 5 关键问句结果符合预期
- [ ] A → C 降级 1 例验证通过
- [ ] 全套 pytest ≥ 230 passed
```

- [ ] **Step 5: 在 `README.md` Phase 3 段后追加 Phase 4a 段**

定位到 README.md 中 "## Phase 3 — 真 LLM + LangGraph" 段末尾（在 "## 设计与实施文档" 之前），插入：

```markdown

## Phase 4a — A 路径扩展（GROUP BY + 时间序列 + 二维交叉）

Phase 4a 把 6 个治理 metric 升级到支持：

- 单维趋势（按 month / quarter）
- 单维分类拆分（product_type / channel / region）
- 二维交叉（month × dim → multi-line；dim × dim → stacked bar）

不支持的组合自动降级 C 路径，前端"未治理"徽标提示。

每个 metric 一个 `xs_abi/data/metrics/<name>.py` 模块（~10 LOC）+ 共享 `_build_sql` helper。
`xs_abi/data/metric_sql.py` 改 compat shim，manifest/verify 接口零改动。

详见 [`docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-26-phase4a-a-path-extension.md)。
```

- [ ] **Step 6: 提交**

```bash
git add README.md docs/superpowers/notes/2026-04-25-phase3-uat.md
git commit -m "docs(phase4a): add UAT verification + README section"
```

---

## 验收清单（Phase 4a 完成）

- [ ] `pytest -v` 全绿（≥ 230 passed）
- [ ] `pytest -m llm_real -v` 5 cassette 重放仍通过（A 路径返回 multi-line/bar 但仍 path=A）
- [ ] `tests/test_data_verify.py` 全绿（manifest 比对值不漂移）
- [ ] 浏览器输入 "近 3 个月放款情况" 看到 3 行 line chart
- [ ] 浏览器输入 "渠道级 M3+ 趋势" 看到 multi-line
- [ ] 浏览器输入 "在贷余额按产品类型拆" 看到 bar chart
- [ ] 不支持组合（如"不良率按年龄段拆"）orchestrator 降级 C 路径
- [ ] `xs_abi/data/metric_sql.py` 是 compat shim（< 50 LOC）
- [ ] `xs_abi/data/metrics/` 子包存在 6 个 metric 模块 + `_builder.py`
