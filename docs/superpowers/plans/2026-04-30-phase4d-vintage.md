# Phase 4d — Vintage 矩阵分析 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现银行业标准 Vintage 矩阵分析 — 3 个 cumulative ever delinquent metric (D1+/D7+/D30+) + heatmap 图表类型 + 客群拆切片器 + 放款金额参考列。

**Architecture:** 新独立 `_vintage_builder.py` 处理 cumulative ever delinquent SQL（window function over loan_id × cohort × MOB）；3 个 metric 共享 builder 通过 K 阈值参数化。前端新增 `vintage_view.py` 组件检测 chart_type=heatmap 自动路由（含切片器 + small multiples toggle + heatmap/table toggle）。

**Tech Stack:** Python 3.11+ / DuckDB / Pydantic v2 / NiceGUI / ECharts heatmap

**Spec reference:** `docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`

---

## File Structure

### Created
```
semantic/models/vintage.yml                         # 新域：3 vintage metric 声明
xs_abi/data/metrics/_vintage_builder.py             # cumulative ever delinquent SQL builder
xs_abi/data/metrics/vintage_d1plus_rate.py          # K=1 composer
xs_abi/data/metrics/vintage_d7plus_rate.py          # K=7 composer
xs_abi/data/metrics/vintage_d30plus_rate.py         # K=30 composer
xs_abi/app/components/vintage_view.py               # 切片器 + heatmap/table toggle + small multiples
tests/test_data_metrics_vintage_builder.py          # builder 单测（mock spec）
tests/test_data_metrics_vintage_d1plus_rate.py
tests/test_data_metrics_vintage_d7plus_rate.py
tests/test_data_metrics_vintage_d30plus_rate.py
tests/test_app_vintage_view.py                      # 前端组件渲染测试
```

### Modified
```
xs_abi/data/metrics/__init__.py                     # 注册 3 个 vintage composer
xs_abi/data/manifest.py                             # 加 6 条 vintage entries
xs_abi/app/components/result_chart.py               # 加 _heatmap_option
xs_abi/agents/viz_picker.py                         # 加 _rule_heatmap
xs_abi/agents/prompts/viz_picker.j2                 # 候选枚举 8→9（加 heatmap）
xs_abi/agents/prompts/planner.j2                    # 加 vintage 关键词识别
xs_abi/app/components/result_view.py                # 检测 heatmap → 路由 vintage_view
README.md                                           # 顶部 quote + Phase 4d 段
```

---

## Task 1 — `_vintage_builder.py` 接口 schema + 输出契约 (mock test)

**Files:**
- Create: `xs_abi/data/metrics/_vintage_builder.py`
- Create: `tests/test_data_metrics_vintage_builder.py`

- [ ] **Step 1: 写失败测试（验证 builder 输出 SQL 字符串结构）**

```python
# tests/test_data_metrics_vintage_builder.py
"""_vintage_builder build_vintage_sql 单测：SQL 字符串结构验证（不连 DuckDB）."""
from __future__ import annotations

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql


def test_basic_no_segment_dim():
    """无客群拆 → segment 列填 'all'，无 GROUP BY segment."""
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = build_vintage_sql(spec, intent)
    # 关键 SQL 片段
    assert "FROM dws_loan_daily_snapshot" in sql
    assert "DATE_TRUNC('month', disbursement_date)" in sql
    assert "max_dpd_in_mob >= 30" in sql
    assert "AGE(stat_date, disbursement_date)" in sql
    # 6 列输出
    for col in ("cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"):
        assert col in sql.lower() or f"AS {col}" in sql or f"as {col}" in sql.lower()
    # 无客群 dim 时 segment = 'all'
    assert "'all'" in sql.lower()


def test_with_segment_dim_channel():
    spec = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = build_vintage_sql(spec, intent)
    assert "channel" in sql
    # GROUP BY 含 channel（segment 拆）
    assert "channel" in sql.lower()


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
```

- [ ] **Step 2: 运行测试确认失败**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_data_metrics_vintage_builder.py -v
```

Expected: ImportError / ModuleNotFoundError on `_vintage_builder`

- [ ] **Step 3: 写 `_vintage_builder.py`**

```python
"""Vintage SQL builder — cumulative ever delinquent (cohort × MOB × optional segment).

设计：3 个 vintage metric (D1+/D7+/D30+) 共享此 builder，通过 dpd_threshold 参数化.
SQL 形态：window function MAX over loan_id × mob，输出 6 列 [cohort, mob, segment,
dpd_rate, cohort_amount, cohort_count].
"""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import UnsupportedDimensions

_VALID_SEGMENT_DIMS = ("channel", "product_type", "income_level", "credit_score_bin")


@dataclass(frozen=True)
class VintageSpec:
    """Vintage metric 描述：name + dpd 阈值."""
    name: str
    dpd_threshold: int  # 1 / 7 / 30


def build_vintage_sql(spec: VintageSpec, intent: ParsedIntent) -> str:
    """构造 vintage SQL.

    intent.dimensions 含 segment dim → 走客群拆 GROUP BY；不含 → segment='all'.
    抛 UnsupportedDimensions：dim 不在白名单.
    """
    # 选 segment_dim（dimensions 优先；filter 仅 1 个 segment dim 时也接受作为隐式 segment）
    segment_dim: str | None = None
    if intent.dimensions:
        # 取第一个 segment 类 dim
        for d in intent.dimensions:
            if d in _VALID_SEGMENT_DIMS:
                segment_dim = d
                break
            else:
                raise UnsupportedDimensions(
                    f"{spec.name} 不支持按 {d} 拆分（valid_segment_dims={_VALID_SEGMENT_DIMS}）"
                )

    K = spec.dpd_threshold

    if segment_dim:
        segment_select = f"customer_join.{segment_dim}"
        segment_group = f", customer_join.{segment_dim}"
        # 部分 segment dim 需要 join：channel/product_type 在 dws_loan_daily_snapshot 已有；
        # income_level/credit_score_bin 在 dim_customer，需要 join via cust_id
        if segment_dim in ("channel", "product_type"):
            customer_join_clause = ""
            customer_join_table = "dws_loan_daily_snapshot"
            customer_seg_ref = segment_dim
        else:
            customer_join_clause = """
        JOIN dim_customer ON dim_customer.cust_id = dws_loan_daily_snapshot.cust_id"""
            customer_join_table = "dim_customer"
            customer_seg_ref = f"dim_customer.{segment_dim}"
    else:
        segment_select = "'all'"
        segment_group = ""
        customer_join_clause = ""
        customer_seg_ref = "'all'"

    sql = f"""
WITH loan_mob_max_dpd AS (
    SELECT 
        dws_loan_daily_snapshot.loan_id,
        DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date) AS cohort,
        EXTRACT(YEAR FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) AS mob,
        MAX(dws_loan_daily_snapshot.overdue_days) AS max_dpd_in_mob,
        ANY_VALUE({customer_seg_ref}) AS segment
    FROM dws_loan_daily_snapshot{customer_join_clause}
    WHERE dws_loan_daily_snapshot.loan_status IN ('NORMAL', 'OVERDUE')
        AND EXTRACT(YEAR FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(dws_loan_daily_snapshot.stat_date, dws_loan_daily_snapshot.disbursement_date)) BETWEEN 0 AND 24
    GROUP BY dws_loan_daily_snapshot.loan_id,
             DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date),
             mob
),
loan_ever_delinquent AS (
    SELECT 
        loan_id,
        cohort,
        mob,
        segment,
        MAX(CASE WHEN max_dpd_in_mob >= {K} THEN 1 ELSE 0 END)
            OVER (PARTITION BY loan_id ORDER BY mob 
                  ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS ever_delinquent
    FROM loan_mob_max_dpd
),
cohort_loans AS (
    SELECT 
        DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date) AS cohort,
        ANY_VALUE({customer_seg_ref}) AS segment,
        COUNT(DISTINCT dws_loan_daily_snapshot.loan_id) AS cohort_loan_count,
        SUM(dws_loan_daily_snapshot.loan_amount) AS cohort_loan_amount
    FROM dws_loan_daily_snapshot{customer_join_clause}
    WHERE dws_loan_daily_snapshot.stat_date = dws_loan_daily_snapshot.disbursement_date
    GROUP BY DATE_TRUNC('month', dws_loan_daily_snapshot.disbursement_date)
)
SELECT 
    led.cohort,
    led.mob,
    led.segment,
    SUM(led.ever_delinquent) * 1.0 / NULLIF(MAX(cl.cohort_loan_count), 0) AS dpd_rate,
    MAX(cl.cohort_loan_amount) AS cohort_amount,
    MAX(cl.cohort_loan_count) AS cohort_count
FROM loan_ever_delinquent led
LEFT JOIN cohort_loans cl ON cl.cohort = led.cohort
GROUP BY led.cohort, led.mob, led.segment
ORDER BY led.cohort, led.mob, led.segment
""".strip()

    return sql
```

注意上方 SQL 有简化：当无 segment dim 时，cohort_loans 也不 group by segment（因为 segment 全为 'all'）。当 segment_dim ∈ {income_level, credit_score_bin} 时通过 join dim_customer 取段。当 segment_dim ∈ {channel, product_type} 直接用 loan 表自带列。SQL 在 builder 层统一构造，下游 metric composer 只传 spec + intent。

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_data_metrics_vintage_builder.py -v
```

Expected: 5 PASS

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/_vintage_builder.py tests/test_data_metrics_vintage_builder.py
git commit -m "feat(vintage): _vintage_builder.py + VintageSpec + build_vintage_sql (cumulative ever delinquent)"
```

---

## Task 2 — `vintage_d30plus_rate.py` composer + DuckDB 实跑测试

**Files:**
- Create: `xs_abi/data/metrics/vintage_d30plus_rate.py`
- Create: `tests/test_data_metrics_vintage_d30plus_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试（实跑 DuckDB）**

```python
# tests/test_data_metrics_vintage_d30plus_rate.py
"""vintage_d30plus_rate composer (实跑 DuckDB)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d30plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_basic_no_segment(db_path):
    """无客群拆 → 每行 segment='all'，cohort × MOB 网格."""
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0
    # 列顺序：cohort, mob, segment, dpd_rate, cohort_amount, cohort_count
    assert all(r[2] == "all" for r in rows)
    # 数据合理性：dpd_rate 在 [0, 1]
    assert all(0.0 <= r[3] <= 1.0 for r in rows)
    # MOB 在 [0, 24]
    assert all(0 <= r[1] <= 24 for r in rows)


def test_with_channel_segment(db_path):
    """按 channel 拆 → 多个 segment 值（branch/app/third_party）."""
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["channel"],
    )
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    segments = {r[2] for r in rows}
    # 至少 2 个 channel 值（造数侧 3 个）
    assert len(segments) >= 2


def test_with_income_level_segment_via_join(db_path):
    """按 income_level 拆 → 走 dim_customer join."""
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["income_level"],
    )
    sql = compose(intent)
    assert "dim_customer" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    segments = {r[2] for r in rows}
    assert "low" in segments or "mid" in segments or "high" in segments


def test_unsupported_dim_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["vintage_d30plus_rate"],
        dimensions=["age_bin"],
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)


def test_cohort_amount_present_and_positive(db_path):
    """放款金额参考列都 > 0（有数据的 cohort）."""
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert all(r[4] > 0 for r in rows)
```

- [ ] **Step 2: 运行确认失败**

```bash
pytest tests/test_data_metrics_vintage_d30plus_rate.py -v
```

- [ ] **Step 3: 写 composer**

```python
# xs_abi/data/metrics/vintage_d30plus_rate.py
"""Vintage D30+ 率：cumulative ever delinquent at MOB N (≥30 dpd).

业务定义：在 cohort 月放款的贷款中，到 MOB 第 N 月时，
曾经有 max(overdue_days) ≥ 30 的占比.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql

_SPEC = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)


def compose(intent: ParsedIntent) -> str:
    return build_vintage_sql(_SPEC, intent)
```

- [ ] **Step 4: 注册到 `__init__.py`**

修改 `xs_abi/data/metrics/__init__.py` —— 加 import + COMPOSERS entry：

```python
# 加 import：
from xs_abi.data.metrics.vintage_d30plus_rate import compose as _vintage_d30plus_rate

# COMPOSERS dict 加：
    "vintage_d30plus_rate": _vintage_d30plus_rate,
```

- [ ] **Step 5: 运行测试确认通过**

```bash
pytest tests/test_data_metrics_vintage_d30plus_rate.py -v
```

Expected: 5 PASS

- [ ] **Step 6: 跑全套 metric 测试无回归**

```bash
pytest tests/test_data_metrics_*.py 2>&1 | tail -3
```

Expected: 79 + 10 (5 builder + 5 d30plus) = ~89 PASS

- [ ] **Step 7: Commit**

```bash
git add xs_abi/data/metrics/vintage_d30plus_rate.py tests/test_data_metrics_vintage_d30plus_rate.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): vintage_d30plus_rate A composer (cumulative ever delinquent)"
```

---

## Task 3 — `vintage_d7plus_rate.py` composer

**Files:**
- Create: `xs_abi/data/metrics/vintage_d7plus_rate.py`
- Create: `tests/test_data_metrics_vintage_d7plus_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_vintage_d7plus_rate.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d7plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_threshold_in_sql(db_path):
    """K=7 阈值出现在 CASE WHEN."""
    intent = ParsedIntent(metrics=["vintage_d7plus_rate"])
    sql = compose(intent)
    assert "max_dpd_in_mob >= 7" in sql


def test_basic_run(db_path):
    intent = ParsedIntent(metrics=["vintage_d7plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0
    assert all(0.0 <= r[3] <= 1.0 for r in rows)


def test_d7_rate_geq_d30_rate(db_path):
    """业务不变量：同 cohort × MOB × segment，D7+ 率 ≥ D30+ 率（曾经 7+ ⊇ 曾经 30+）."""
    from xs_abi.data.metrics.vintage_d30plus_rate import compose as compose_d30
    intent = ParsedIntent(metrics=["vintage_d7plus_rate"])
    intent_d30 = ParsedIntent(metrics=["vintage_d30plus_rate"])
    sql_d7 = compose(intent)
    sql_d30 = compose_d30(intent_d30)
    with duckdb.connect(str(db_path), read_only=True) as con:
        d7_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d7).fetchall()}
        d30_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d30).fetchall()}
    common_keys = set(d7_rows) & set(d30_rows)
    assert len(common_keys) > 0
    # 浮点容差 1e-6 防止 cohort_loan_count 边界 NULL 导致的 NULL == NULL 比较
    violations = [k for k in common_keys if d7_rows[k] + 1e-6 < d30_rows[k]]
    assert not violations, f"D7+ < D30+ at: {violations[:3]}"
```

- [ ] **Step 2-7：复用 Task 2 模式**

写 composer：

```python
# xs_abi/data/metrics/vintage_d7plus_rate.py
"""Vintage D7+ 率：cumulative ever delinquent at MOB N (≥7 dpd)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql

_SPEC = VintageSpec(name="vintage_d7plus_rate", dpd_threshold=7)


def compose(intent: ParsedIntent) -> str:
    return build_vintage_sql(_SPEC, intent)
```

注册 `__init__.py`，跑测试，commit：

```bash
pytest tests/test_data_metrics_vintage_d7plus_rate.py -v
git add xs_abi/data/metrics/vintage_d7plus_rate.py tests/test_data_metrics_vintage_d7plus_rate.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): vintage_d7plus_rate A composer (K=7)"
```

---

## Task 4 — `vintage_d1plus_rate.py` composer

**Files:**
- Create: `xs_abi/data/metrics/vintage_d1plus_rate.py`
- Create: `tests/test_data_metrics_vintage_d1plus_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_vintage_d1plus_rate.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.vintage_d1plus_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_threshold_is_1(db_path):
    intent = ParsedIntent(metrics=["vintage_d1plus_rate"])
    sql = compose(intent)
    assert "max_dpd_in_mob >= 1" in sql


def test_basic_run_d1(db_path):
    intent = ParsedIntent(metrics=["vintage_d1plus_rate"])
    sql = compose(intent)
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) > 0


def test_d1_rate_geq_d7_rate(db_path):
    """业务不变量：D1+ ≥ D7+（曾经 1+ ⊇ 曾经 7+）."""
    from xs_abi.data.metrics.vintage_d7plus_rate import compose as compose_d7
    sql_d1 = compose(ParsedIntent(metrics=["vintage_d1plus_rate"]))
    sql_d7 = compose_d7(ParsedIntent(metrics=["vintage_d7plus_rate"]))
    with duckdb.connect(str(db_path), read_only=True) as con:
        d1_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d1).fetchall()}
        d7_rows = {(r[0], r[1], r[2]): r[3] for r in con.execute(sql_d7).fetchall()}
    common = set(d1_rows) & set(d7_rows)
    violations = [k for k in common if d1_rows[k] + 1e-6 < d7_rows[k]]
    assert not violations, f"D1+ < D7+ at: {violations[:3]}"
```

- [ ] **Step 2-7：写 composer + 注册 + 跑测 + commit**

```python
# xs_abi/data/metrics/vintage_d1plus_rate.py
"""Vintage D1+ 率：cumulative ever delinquent at MOB N (≥1 dpd)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql

_SPEC = VintageSpec(name="vintage_d1plus_rate", dpd_threshold=1)


def compose(intent: ParsedIntent) -> str:
    return build_vintage_sql(_SPEC, intent)
```

注册 `__init__.py`，跑：

```bash
pytest tests/test_data_metrics_vintage_d1plus_rate.py -v
git add xs_abi/data/metrics/vintage_d1plus_rate.py tests/test_data_metrics_vintage_d1plus_rate.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): vintage_d1plus_rate A composer (K=1)"
```

---

## Task 5 — `semantic/models/vintage.yml` 域 YAML

**Files:**
- Create: `semantic/models/vintage.yml`

- [ ] **Step 1: 写完整 YAML**

```yaml
# semantic/models/vintage.yml
domain: vintage
owner: risk_modeling@bank.com
version: "1.0.0"
description: "Vintage 矩阵分析专题 — cumulative ever delinquent (cohort × MOB × segment)"

entities:
  - name: vintage_loan
    primary_key: loan_id
    description: "Vintage 分析视角的贷款（与 asset_quality 共享 dws_loan_daily_snapshot）"
    synonyms: [vintage 贷款, cohort 贷款]

datasources:
  - name: dws_loan_daily_snapshot
    type: duckdb
    entity: vintage_loan
    description: "贷款日快照（与 asset_quality 共享）"
    grain: loan_per_day
    fields:
      - { name: loan_id, type: string }
      - { name: cust_id, type: string }
      - { name: disbursement_date, type: date }
      - { name: stat_date, type: date }
      - { name: overdue_days, type: int }
      - { name: loan_amount, type: "decimal(18,2)" }
      - { name: loan_status, type: string }

dimensions:
  - name: cohort
    label: "放款 cohort（月份）"
    synonyms: [cohort, 放款月份, vintage cohort]
    source:
      datasource: dws_loan_daily_snapshot
      expression: "DATE_TRUNC('month', disbursement_date)"
    type: time
    grains: [month]
    default_grain: month

  - name: mob
    label: "MOB 月份距"
    synonyms: [MOB, months on book, 放款后月数]
    source:
      datasource: dws_loan_daily_snapshot
      expression: |
        EXTRACT(YEAR FROM AGE(stat_date, disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(stat_date, disbursement_date))
    type: numerical

metrics:
  - name: vintage_d1plus_rate
    label: "Vintage D1+ 率"
    description: "Vintage 视角累计有过 ≥1 天逾期的贷款占比（按 cohort × MOB）"
    synonyms: [D1+ vintage, vintage 1+ 逾期, vintage 早期表现]
    type: cohort
    sql_template: vintage_template
    requires_params: [dpd_threshold]
    format: percent
    precision: 4
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [channel, product_type, income_level, credit_score_bin]
    valid_grains: [month]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "cumulative ever delinquent: MOB N 时累计有过 ≥1 dpd 的占比，不是当期 snapshot"
      - "MOB 范围 0-24（PoC 限制；MOB=0 即放款当月通常都是 0%）"

  - name: vintage_d7plus_rate
    label: "Vintage D7+ 率"
    description: "Vintage 视角累计有过 ≥7 天逾期的贷款占比"
    synonyms: [D7+ vintage, vintage 7+ 逾期]
    type: cohort
    sql_template: vintage_template
    requires_params: [dpd_threshold]
    format: percent
    precision: 4
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [channel, product_type, income_level, credit_score_bin]
    valid_grains: [month]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "cumulative ever delinquent: K=7 阈值"

  - name: vintage_d30plus_rate
    label: "Vintage D30+ 率"
    description: "Vintage 视角累计有过 ≥30 天逾期的贷款占比"
    synonyms: [D30+ vintage, vintage 30+ 逾期, M1+ vintage]
    type: cohort
    sql_template: vintage_template
    requires_params: [dpd_threshold]
    format: percent
    precision: 4
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [channel, product_type, income_level, credit_score_bin]
    valid_grains: [month]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "cumulative ever delinquent: K=30 阈值（业内"M1 vintage"标杆）"

business_rules:
  - id: rule_vintage_mob_definition
    text: "MOB N = 从 disbursement_date 到 stat_date 的整月数；MOB=0 即放款当月"
    applies_to: [vintage_d1plus_rate, vintage_d7plus_rate, vintage_d30plus_rate]
  - id: rule_vintage_cumulative_semantic
    text: "Cumulative ever delinquent: vintage cell (cohort, MOB) 表示该 cohort 累计有过逾期的占比，window function 累计 max"
    applies_to: [vintage_d1plus_rate, vintage_d7plus_rate, vintage_d30plus_rate]
```

- [ ] **Step 2: 跑 schema lint**

```bash
.venv/bin/xs-abi schema lint
```

(若 PATH 失效用 `python -m xs_abi.cli schema lint`)

Expected: `OK: 6 域，19 metric，无 lint 错误` (asset_quality 6 + customer 2 + product 0 + credit_application 6 + collection 2 + vintage 3 = 19)

- [ ] **Step 3: 跑 loader 测试** —— 期望 metric set 加 3 个 vintage

修改 `tests/test_semantic_loader.py:78-83`，加 3 个 vintage metric 到期望 set：

```python
    assert set(names) == {
        "overdue_rate_m3", "new_loan_amount", "principal_balance",
        "approval_rate", "collection_recovery_rate",
        "overdue_rate_m1", "avg_loan_amount",
        "customer_count", "new_customer_count",
        "reject_rate", "apply_count", "strategy_hit_rate",
        "model_ks", "model_psi", "model_auc",
        "collection_case_count",
        "vintage_d1plus_rate", "vintage_d7plus_rate", "vintage_d30plus_rate",
    }
```

```bash
pytest tests/test_semantic_loader.py -v
pytest tests/ -k "semantic or schema" 2>&1 | tail -3
```

Expected: 全 PASS

- [ ] **Step 4: Commit**

```bash
git add semantic/models/vintage.yml tests/test_semantic_loader.py
git commit -m "feat(semantic): vintage.yml — 3 vintage metric (D1+/D7+/D30+) + cohort/mob 派生 dim"
```

---

## Task 6 — manifest.py 加 vintage entries

**Files:**
- Modify: `xs_abi/data/manifest.py`

- [ ] **Step 1: 在 `generate_manifest` 函数末尾（`con.close()` 前）追加 vintage 段**

```python
# === vintage_d30plus_rate (2 cell：老 cohort 远 MOB) ===
target_pairs = [
    {"cohort_target": "2025-01-01", "mob_target": 12},
    {"cohort_target": "2025-04-01", "mob_target": 6},
]
for tp in target_pairs:
    sql = METRIC_SQL["vintage_d30plus_rate"]({})
    # 单 cell：从全表结果中筛
    rows = con.execute(sql).fetchall()
    val = next(
        (r[3] for r in rows
         if str(r[0]) == tp["cohort_target"] and r[1] == tp["mob_target"] and r[2] == "all"),
        None,
    )
    if val is None:
        continue
    known_values.append({
        "metric": "vintage_d30plus_rate",
        "filters": {"cohort": tp["cohort_target"], "mob": str(tp["mob_target"])},
        "expected_value": round(float(val), 4),
        "tolerance": 0.05,  # vintage 数据天然稀疏，容差大
    })

# === vintage_d7plus_rate (2 cell) ===
for tp in target_pairs:
    sql = METRIC_SQL["vintage_d7plus_rate"]({})
    rows = con.execute(sql).fetchall()
    val = next(
        (r[3] for r in rows
         if str(r[0]) == tp["cohort_target"] and r[1] == tp["mob_target"] and r[2] == "all"),
        None,
    )
    if val is None:
        continue
    known_values.append({
        "metric": "vintage_d7plus_rate",
        "filters": {"cohort": tp["cohort_target"], "mob": str(tp["mob_target"])},
        "expected_value": round(float(val), 4),
        "tolerance": 0.05,
    })

# === vintage_d1plus_rate (2 cell) ===
for tp in target_pairs:
    sql = METRIC_SQL["vintage_d1plus_rate"]({})
    rows = con.execute(sql).fetchall()
    val = next(
        (r[3] for r in rows
         if str(r[0]) == tp["cohort_target"] and r[1] == tp["mob_target"] and r[2] == "all"),
        None,
    )
    if val is None:
        continue
    known_values.append({
        "metric": "vintage_d1plus_rate",
        "filters": {"cohort": tp["cohort_target"], "mob": str(tp["mob_target"])},
        "expected_value": round(float(val), 4),
        "tolerance": 0.05,
    })
```

注：由于 vintage SQL 输出 6 列且每行 1 个 cell，manifest 验证逻辑用"在多行结果中筛单 cell"模式；filter 仅作 metadata 记录（verify 时 verify.py 重跑全表 SQL 然后筛同样 cell 比对）。

verify.py 的现有逻辑会用 `METRIC_SQL[metric](filters)(filters)`；vintage builder 不接受 cohort/mob 作 filter（不在 valid_segment_dims）。所以 verify 时 vintage 的"filter 字段"被 builder 忽略，跑全表 SQL → verify.py 现有逻辑会拿第一行做比较，不准。

**因此本 task 同时需要修改 `xs_abi/data/verify.py`**：当 metric 名是 vintage_* 时，从 manifest entry 的 filters 中提取 cohort/mob 在结果中筛单 cell：

```python
# verify.py: run_verification() 内，process_one_entry 处加分支
if metric.startswith("vintage_"):
    # 跑全表，从结果中筛单 cell
    sql = METRIC_SQL[metric]({})
    all_rows = con.execute(sql).fetchall()
    cohort_target = filters.get("cohort")
    mob_target = int(filters.get("mob", 0))
    actual = next(
        (r[3] for r in all_rows
         if str(r[0]) == cohort_target and r[1] == mob_target and r[2] == "all"),
        None,
    )
    if actual is None:
        result.failed += 1
        result.failures.append(f"{metric} cell not found: cohort={cohort_target} mob={mob_target}")
        continue
```

实施时：先看 `xs_abi/data/verify.py::run_verification` 现有结构，在 metric 分支之前判断 vintage_* 走特殊路径，其他走原逻辑。

- [ ] **Step 2: 重新生成 manifest**

```bash
.venv/bin/xs-abi data manifest
```

Expected: ~49 条 entries（43 现有 + 6 新 vintage，假设 model_v3 仍 skip）

- [ ] **Step 3: 跑 verify 全过**

```bash
.venv/bin/xs-abi data verify
```

Expected: 49/49 全过

- [ ] **Step 4: 跑 manifest 单测**

```bash
pytest tests/test_data_manifest.py tests/test_data_verify.py -v
```

Expected: 全 PASS

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/manifest.py xs_abi/data/verify.py
git commit -m "feat(manifest): 加 vintage 6 entries + verify.py 支持 vintage_* metric 单 cell 验证"
```

---

## Task 7 — `_heatmap_option` ECharts builder

**Files:**
- Modify: `xs_abi/app/components/result_chart.py`
- Modify: `tests/test_app_result_chart.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/test_app_result_chart.py` 末尾：

```python
def test_heatmap_basic():
    """vintage 6 列结果 → heatmap option（segment='all' filter）."""
    from xs_abi.app.components.result_chart import build_echart_option
    rows = [
        ("2025-01-01", 0, "all", 0.0, 1000000.0, 100),
        ("2025-01-01", 1, "all", 0.05, 1000000.0, 100),
        ("2025-01-01", 2, "all", 0.10, 1000000.0, 100),
        ("2025-02-01", 0, "all", 0.0, 800000.0, 80),
        ("2025-02-01", 1, "all", 0.04, 800000.0, 80),
    ]
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    opt = build_echart_option(columns, rows, "heatmap")
    assert opt["series"][0]["type"] == "heatmap"
    assert "visualMap" in opt
    # X 轴 MOB
    assert opt["xAxis"]["data"] == ["0", "1", "2"]
    # Y 轴 cohort（最新在顶部，按降序）
    assert opt["yAxis"]["data"][0].startswith("2025-02") or "2025-02" in opt["yAxis"]["data"][0]


def test_heatmap_filters_segment():
    """多 segment 时只渲染 selected_segment（默认 'all'）."""
    from xs_abi.app.components.result_chart import build_echart_option
    rows = [
        ("2025-01-01", 1, "all", 0.05, 1.0, 100),
        ("2025-01-01", 1, "branch", 0.04, 1.0, 50),
        ("2025-01-01", 1, "app", 0.06, 1.0, 50),
    ]
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    opt = build_echart_option(columns, rows, "heatmap")
    # 默认 'all' 段：1 个 cell
    series_data = opt["series"][0]["data"]
    assert len(series_data) == 1


def test_heatmap_empty_rows_skips():
    from xs_abi.app.components.result_chart import build_echart_option
    opt = build_echart_option(
        ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"],
        [],
        "heatmap",
    )
    assert opt == {"_skip": True}
```

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 在 `result_chart.py` 加 `_heatmap_option` + dispatch 分支**

在 `_funnel_option` 后添加：

```python
def _heatmap_option(
    columns: list[str], 
    rows: list[list], 
    selected_segment: str = "all",
) -> dict:
    """Vintage heatmap — cohort × MOB → dpd_rate 颜色梯度.
    
    输入 6 列 [cohort, mob, segment, dpd_rate, cohort_amount, cohort_count].
    仅渲染 segment = selected_segment 的行（默认 'all'）.
    Y 轴 cohort 倒序（最新在顶）.
    """
    if not rows:
        return {"_skip": True}
    filtered = [r for r in rows if str(r[2]) == selected_segment]
    if not filtered:
        return {"_skip": True}
    cohorts = sorted({str(r[0]) for r in filtered}, reverse=True)
    mobs = sorted({int(r[1]) for r in filtered})
    cohort_to_idx = {c: i for i, c in enumerate(cohorts)}
    mob_to_idx = {m: i for i, m in enumerate(mobs)}
    data = [
        [mob_to_idx[int(r[1])], cohort_to_idx[str(r[0])], r[3]]
        for r in filtered
    ]
    return {
        "tooltip": {"position": "top"},
        "grid": {"top": 50, "bottom": 60, "left": 80, "right": 30},
        "xAxis": {
            "type": "category", 
            "data": [str(m) for m in mobs], 
            "name": "MOB",
        },
        "yAxis": {
            "type": "category", 
            "data": cohorts,
            "name": "Cohort",
        },
        "visualMap": {
            "min": 0, "max": 0.10, 
            "calculable": True,
            "orient": "horizontal",
            "left": "center",
            "bottom": 10,
            "inRange": {"color": ["#ffffff", "#fffacd", "#dc2626"]},
        },
        "series": [{
            "type": "heatmap",
            "data": data,
            "label": {"show": True, "formatter": "{c}"},
        }],
    }
```

更新 `build_echart_option` dispatch 加分支：

```python
    if chart_type == "heatmap":         return _heatmap_option(columns, rows)
```

放在 `funnel` 之后。

- [ ] **Step 4: 运行测试通过**

```bash
pytest tests/test_app_result_chart.py -v
```

Expected: 9 PASS（原 6 + 3 新 heatmap）

- [ ] **Step 5: Commit**

```bash
git add xs_abi/app/components/result_chart.py tests/test_app_result_chart.py
git commit -m "feat(app): result_chart 加 heatmap 类型 (vintage 矩阵渲染)"
```

---

## Task 8 — `_rule_heatmap` viz_picker 规则 + prompt 更新

**Files:**
- Modify: `xs_abi/agents/viz_picker.py`
- Modify: `xs_abi/agents/prompts/viz_picker.j2`
- Modify: `tests/test_agents_viz_picker.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/test_agents_viz_picker.py` 末尾：

```python
def test_pick_heatmap_for_vintage_metric():
    """vintage metric 6 列输出 → heatmap."""
    from xs_abi.agents.viz_picker import pick_viz
    from xs_abi.agents.state import ParsedIntent
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    rows = [("2025-01-01", 0, "all", 0.0, 1.0, 100)]
    intent = ParsedIntent(metrics=["vintage_d30plus_rate"])
    chart_type, _ = pick_viz(columns, rows, "vintage 表现", intent=intent)
    assert chart_type == "heatmap"


def test_no_heatmap_when_metric_not_vintage():
    """非 vintage metric 即使列形态相同也不走 heatmap（误判保护）."""
    from xs_abi.agents.viz_picker import pick_viz
    from xs_abi.agents.state import ParsedIntent
    columns = ["cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"]
    rows = [("2025-01-01", 0, "all", 0.0, 1.0, 100)]
    intent = ParsedIntent(metrics=["overdue_rate_m3"])  # 非 vintage
    chart_type, _ = pick_viz(columns, rows, "?", intent=intent)
    assert chart_type != "heatmap"
```

- [ ] **Step 2: 修改 `viz_picker.py::pick_viz` 签名加 `intent` 可选参数**

当前 `pick_viz(columns, rows, user_query, llm=None)` —— 加可选 `intent: ParsedIntent | None = None` 参数：

```python
async def pick_viz(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient | None = None,
    intent=None,  # ParsedIntent，用于 vintage 等需要看 metric 名的规则
) -> Any:
    """返回 (chart_type, echarts_option)；llm 传入时未命中规则会异步调用."""
    rule_result = _try_rules(columns, rows, intent=intent)
    if rule_result is not None:
        return rule_result
    if llm is None:
        return "table", _table_option(columns, rows)
    return _llm_fallback(columns, rows, user_query, llm)
```

`_try_rules` 也加 `intent` 参数：

```python
def _try_rules(columns, rows, intent=None):
    n_rows = len(rows)
    n_cols = len(columns)
    if n_rows == 0 or n_cols == 0:
        return None
    # 优先级：heatmap (vintage) > funnel > pie > multi-line > bar_stacked > 现有
    for rule in (_rule_heatmap,):  # 需 intent 的规则放最前
        result = rule(columns, rows, intent)
        if result is not None:
            return result
    for rule in (_rule_funnel, _rule_pie, _rule_multi_line, _rule_bar_stacked):
        result = rule(columns, rows)
        if result is not None:
            return result
    # ... 现有 fallback 不变
```

- [ ] **Step 3: 加 `_rule_heatmap` 规则**

```python
_VINTAGE_METRIC_PREFIXES = ("vintage_",)


def _rule_heatmap(columns, rows, intent) -> tuple[str, dict] | None:
    """vintage metric 输出（6 列含 cohort/mob/segment/dpd_rate/cohort_amount/cohort_count）→ heatmap."""
    expected_cols = {"cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"}
    if intent and set(columns) >= expected_cols and rows:
        if any(m.startswith(_VINTAGE_METRIC_PREFIXES) 
               for m in (intent.metrics or [])):
            from xs_abi.app.components.result_chart import build_echart_option
            return "heatmap", build_echart_option(columns, rows, "heatmap")
    return None
```

- [ ] **Step 4: 修 orchestrator 调用 pick_viz 时传 intent**

`xs_abi/agents/orchestrator.py` 中找 `pick_viz(columns, rows, user_query, llm=...)` 调用，加 `intent=state.parsed_intent`：

```python
chart_type, chart_option = await pick_viz(
    columns=state.columns,
    rows=state.rows,
    user_query=state.user_query,
    llm=llm,
    intent=state.parsed_intent,
)
```

- [ ] **Step 5: 更新 viz_picker.j2 prompt 候选枚举加 heatmap**

`xs_abi/agents/prompts/viz_picker.j2` 找到 chart_type 候选段，加 `heatmap` 描述：

```
- heatmap: vintage 矩阵 (cohort × MOB)；仅 vintage metric 触发
```

- [ ] **Step 6: 跑测试**

```bash
pytest tests/test_agents_viz_picker.py -v
```

Expected: 14 PASS（原 12 + 2 新 heatmap）

- [ ] **Step 7: Commit**

```bash
git add xs_abi/agents/viz_picker.py xs_abi/agents/prompts/viz_picker.j2 xs_abi/agents/orchestrator.py tests/test_agents_viz_picker.py
git commit -m "feat(viz_picker): 加 _rule_heatmap (vintage metric → heatmap) + pick_viz 加 intent 参数"
```

---

## Task 9 — `vintage_view.py` 前端组件（切片器 + heatmap/table toggle）

**Files:**
- Create: `xs_abi/app/components/vintage_view.py`
- Create: `tests/test_app_vintage_view.py`

- [ ] **Step 1: 写组件结构骨架**

```python
# xs_abi/app/components/vintage_view.py
"""Vintage 专用视图：切片器（segment 选择）+ heatmap/table 视图 toggle + small multiples toggle.

只在 chart_type='heatmap' 时启用（result_view 路由）.
"""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.components.result_chart import build_echart_option
from xs_abi.app.components.result_table import result_table
from xs_abi.app.theme import COLORS


def _format_amount(amt: float) -> str:
    """放款金额格式化：> 1M 显示百万，否则千位."""
    if amt >= 1_000_000:
        return f"¥{amt/1_000_000:.1f}M"
    if amt >= 1000:
        return f"¥{amt/1000:.1f}K"
    return f"¥{amt:.0f}"


def vintage_view(result: Any) -> None:
    """渲染 vintage 视图.
    
    result 应为含 columns/rows 的对象，columns 为 6 列 vintage 输出.
    """
    if not result.rows:
        ui.label("无 vintage 数据").style(f"color: {COLORS['text_dim']};")
        return
    
    columns = result.columns
    rows = result.rows
    
    # 提取所有 segment 值
    segments = sorted({str(r[2]) for r in rows})
    has_multi_segment = len(segments) > 1 and segments != ["all"]
    
    # 顶部控制条
    selected_segment = {"value": segments[0]}  # 默认第一个（通常 'all'）
    view_mode = {"value": "heatmap"}            # 'heatmap' | 'table'
    show_multiples = {"value": False}            # small multiples toggle
    
    main_area = ui.column().classes("w-full")
    
    def _refresh():
        main_area.clear()
        with main_area:
            if show_multiples.value and has_multi_segment:
                _render_multiples(columns, rows, segments, view_mode.value)
            else:
                _render_single(columns, rows, selected_segment.value, view_mode.value)
    
    with ui.row().classes("w-full items-center gap-4 p-2").style(
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        if has_multi_segment:
            ui.label("客群:").style(f"color: {COLORS['text_dim']};")
            ui.select(
                options=segments,
                value=selected_segment["value"],
                on_change=lambda e: (
                    selected_segment.update(value=e.value),
                    _refresh(),
                ),
            ).style("min-width: 120px;")
        ui.label("视图:").style(f"color: {COLORS['text_dim']};")
        ui.toggle(
            options=["heatmap", "table"],
            value=view_mode["value"],
            on_change=lambda e: (
                view_mode.update(value=e.value),
                _refresh(),
            ),
        )
        if has_multi_segment:
            ui.switch(
                "Small multiples",
                value=show_multiples["value"],
                on_change=lambda e: (
                    show_multiples.update(value=e.value),
                    _refresh(),
                ),
            )
    
    _refresh()


def _render_single(columns, rows, selected_segment, view_mode):
    """单 segment 视图（含放款金额参考列）."""
    if view_mode == "heatmap":
        # 左侧 cohort_amount KPI 列 + 右侧 heatmap
        with ui.row().classes("w-full"):
            with ui.column().classes("w-32 p-2 gap-1"):
                ui.label("放款金额").style(
                    f"font-size: 11px; color: {COLORS['text_dim']};"
                )
                # cohort 倒序（与 heatmap Y 轴对齐）
                seg_rows = [r for r in rows if str(r[2]) == selected_segment]
                cohort_to_amount = {
                    str(r[0]): r[4] for r in seg_rows
                }
                cohorts_sorted = sorted(cohort_to_amount, reverse=True)
                for c in cohorts_sorted:
                    ui.label(_format_amount(cohort_to_amount[c])).style(
                        "font-size: 12px;"
                    )
            with ui.column().classes("flex-1"):
                opt = build_echart_option(columns, rows, "heatmap")
                # 注意：build_echart_option 用默认 selected_segment='all'；这里要重新调
                from xs_abi.app.components.result_chart import _heatmap_option
                opt = _heatmap_option(columns, rows, selected_segment=selected_segment)
                ui.echart(opt).classes("w-full").style("height: 400px;")
    else:  # table
        # 简化的 table：5 列 [cohort, mob, dpd_rate, cohort_amount, cohort_count]
        seg_rows = [r for r in rows if str(r[2]) == selected_segment]
        # 使用 ui.aggrid 或 NiceGUI 自带 table
        col_defs = [
            {"field": "cohort", "headerName": "Cohort"},
            {"field": "mob", "headerName": "MOB"},
            {"field": "dpd_rate", "headerName": "DPD Rate", "valueFormatter": "(d.value*100).toFixed(2)+'%'"},
            {"field": "cohort_amount", "headerName": "放款金额"},
            {"field": "cohort_count", "headerName": "放款数"},
        ]
        row_dicts = [
            {"cohort": str(r[0]), "mob": r[1], "dpd_rate": r[3],
             "cohort_amount": r[4], "cohort_count": r[5]}
            for r in seg_rows
        ]
        ui.aggrid({
            "columnDefs": col_defs,
            "rowData": row_dicts,
        }).classes("w-full").style("height: 400px;")


def _render_multiples(columns, rows, segments, view_mode):
    """Small multiples：每个 segment 一个小 panel."""
    # 排除 'all' 段（小图只显示真实客群）
    real_segments = [s for s in segments if s != "all"]
    n = len(real_segments)
    cols_per_row = 2 if n <= 4 else 3
    rows_count = (n + cols_per_row - 1) // cols_per_row
    
    with ui.column().classes("w-full"):
        for i in range(rows_count):
            with ui.row().classes("w-full"):
                for j in range(cols_per_row):
                    idx = i * cols_per_row + j
                    if idx >= n:
                        break
                    seg = real_segments[idx]
                    with ui.column().classes("flex-1 p-2 gap-1"):
                        ui.label(f"客群: {seg}").style(
                            f"font-weight: bold; color: {COLORS['text']};"
                        )
                        if view_mode == "heatmap":
                            from xs_abi.app.components.result_chart import _heatmap_option
                            opt = _heatmap_option(columns, rows, selected_segment=seg)
                            ui.echart(opt).classes("w-full").style("height: 280px;")
                        else:
                            seg_rows = [r for r in rows if str(r[2]) == seg]
                            ui.label(f"{len(seg_rows)} 行（table 视图）").style(
                                f"color: {COLORS['text_dim']};"
                            )
```

- [ ] **Step 2: 加单测（仅渲染 sanity，不验视觉）**

```python
# tests/test_app_vintage_view.py
"""vintage_view 渲染冒烟测试（不验视觉，仅验函数能调用、无 exception）."""
from __future__ import annotations

import pytest


def test_format_amount_million():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(1_500_000) == "¥1.5M"


def test_format_amount_thousand():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(1500) == "¥1.5K"


def test_format_amount_small():
    from xs_abi.app.components.vintage_view import _format_amount
    assert _format_amount(500) == "¥500"
```

- [ ] **Step 3: 跑测试**

```bash
pytest tests/test_app_vintage_view.py -v
```

Expected: 3 PASS

- [ ] **Step 4: Commit**

```bash
git add xs_abi/app/components/vintage_view.py tests/test_app_vintage_view.py
git commit -m "feat(app): vintage_view.py — 切片器 + heatmap/table toggle + small multiples + 放款金额参考列"
```

---

## Task 10 — result_view 路由 vintage_view + Planner prompt vintage 关键词

**Files:**
- Modify: `xs_abi/app/components/result_view.py`
- Modify: `xs_abi/agents/prompts/planner.j2`

- [ ] **Step 1: result_view 检测 chart_type='heatmap' → 路由 vintage_view**

修改 `xs_abi/app/components/result_view.py::result_view`，在 Tab 切换前加 vintage 路由：

定位现有 `# Tab 切换` 那段，前面插：

```python
    # Phase 4d: vintage chart 走专用 view（含切片器 + 视图 toggle）
    if result.chart_type == "heatmap":
        from xs_abi.app.components.vintage_view import vintage_view
        vintage_view(result)
        # vintage view 自带视图切换，不显示 SQL/数据表 tab
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        return
```

- [ ] **Step 2: Planner prompt 加 vintage 关键词**

修改 `xs_abi/agents/prompts/planner.j2` —— 在现有 metric 列表末尾加 3 个 vintage：

```
- Vintage D1+/D7+/D30+ 率 (vintage_d1plus_rate / vintage_d7plus_rate / vintage_d30plus_rate)
  - 同义: vintage 表现, 三角图, cohort 累计逾期, vintage 早期表现
  - 客群拆 dimensions: channel / product_type / income_level / credit_score_bin
```

- [ ] **Step 3: 跑全套测试确认无 regression**

```bash
.venv/bin/xs-abi schema lint
pytest 2>&1 | tail -3
```

Expected: lint OK 6 域 19 metric / pytest 全过

- [ ] **Step 4: Commit**

```bash
git add xs_abi/app/components/result_view.py xs_abi/agents/prompts/planner.j2
git commit -m "feat(app, planner): result_view 路由 heatmap → vintage_view + planner.j2 加 vintage 关键词"
```

---

## Task 11 — 端到端 UAT（浏览器手测 5 题）

**Files:**
- Create: `docs/superpowers/notes/2026-04-30-phase4d-vintage-uat.md`

- [ ] **Step 1: 启动 web**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate
.venv/bin/xs-abi data verify   # 49/49 期望
.venv/bin/xs-abi web --port 8080
```

或后台：

```bash
nohup python -m xs_abi.cli web --port 8080 > /tmp/xs_abi_web.log 2>&1 &
```

- [ ] **Step 2: 浏览器测 5 题**

打开 `http://localhost:8080`：

| # | 题 | 期望 |
|---|---|---|
| 1 | "消费贷的 vintage 表现" | heatmap 显示，segment='all'，左侧放款金额列 |
| 2 | "vintage D30+ 按 income_level 拆" | 切片器出现 (low/mid/high)，默认显示其中一段 |
| 3 | (Q2 后) 切换 small multiples toggle | 同时显示多个 segment 小 heatmap |
| 4 | (Q1 后) 切换 view: heatmap → table | 切换为 AG-Grid 行级数据 |
| 5 | "vintage D1+ 按 channel 拆" | 切片器 (branch/app/third_party)，每个对应不同 vintage 形态 |

- [ ] **Step 3: 记录 UAT 报告**

```markdown
# Phase 4d — Vintage UAT (2026-04-XX)

## 5 题端到端测试

| # | 题 | 期望 | 实际 | OK? |
|---|---|---|---|---|
| 1 | "消费贷的 vintage 表现" | heatmap + 放款金额列 | <填实际> | ✓/✗ |
| ...

## 已知问题（如有）

- ...

## 性能数据

- vintage SQL 跑全表 (~117K rows) 耗时: <ms>
- heatmap 渲染（24 cohort × 24 MOB × N segment）: <ms>
- 切片器切换响应: <ms>

## 验收

- ✓ 所有 metric YAML 加载（19 个）
- ✓ schema lint 通过
- ✓ verify 49/49
- ✓ pytest 全过
- ✓ heatmap 视觉合理
- ✓ 切片器 + small multiples 工作
```

- [ ] **Step 4: Commit UAT 文档**

```bash
git add docs/superpowers/notes/2026-04-30-phase4d-vintage-uat.md
git commit -m "docs(phase4d): UAT 5 题端到端验证（heatmap + 切片器 + multiples + view toggle）"
```

---

## Task 12 — README + 顶部进度 + 提交

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 顶部 quote 加 Phase 4d ✓**

修改顶部 quote 段：

```markdown
> **当前进度（2026-04-30）：** Phase 4d 完成（Vintage 矩阵分析：3 metric D1+/D7+/D30+ + heatmap + 客群拆 + 切片器 UI）。
>
> Phase 1-4c ✓（语义层 / 前端 / LLM / Validator / 语义库扩充 — 18 metric / 4 chart）
> **Phase 4d ✓ Vintage 矩阵（3 metric / heatmap / 切片器 / small multiples / 放款金额参考列）**
> Phase 4e ⏳ 演示打磨（图表触发完善 / 数据字典页 / KPI bundle）
> Phase 4f ⏳ vintage 扩展（charged_off / region / age_bin 客群）+ Critic agent
> Phase 4g ⏳ Benchmark 30 题 + Golden SQL 库
```

- [ ] **Step 2: 在 Phase 4c 段后追加 Phase 4d 段**

```markdown

## Phase 4d — Vintage 矩阵分析

银行风控看家招牌指标：把贷款按放款月份（cohort）分组，跟踪逾期率随 MOB 累积变化，形成上三角形态的矩阵。

- **3 个新 metric**（A 路径，cumulative ever delinquent 语义）：
  - `vintage_d1plus_rate` — ≥1 dpd
  - `vintage_d7plus_rate` — ≥7 dpd
  - `vintage_d30plus_rate` — ≥30 dpd（业内"M1 vintage"标杆）
- **新图表类型 `heatmap`**：cohort × MOB → 颜色梯度（白→黄→红）
- **客群拆**：4 个维度（channel / product_type / income_level / credit_score_bin），通过 dim_customer join
- **切片器 UI**：默认单 segment + Small multiples toggle 并排显示多客群 + heatmap/table 视图 toggle
- **左侧放款金额参考列**：每个 cohort 对齐显示放款体量（识别 cohort 大小避免被噪音误导）
- **Cumulative ever delinquent SQL**：window function `MAX OVER (PARTITION BY loan_id ORDER BY mob)`，DuckDB 原生支持

业务价值：
- 同 cohort 不同 MOB → 看 cohort 的逾期累积速度
- 不同 cohort 同 MOB → 看客群质量漂移
- 不同客群（segmented vintage）→ 看高/低收入、产品类型、渠道之间的 vintage 形态差异

详见 [`docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`](docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-30-phase4d-vintage.md) 与 [UAT](docs/superpowers/notes/2026-04-30-phase4d-vintage-uat.md)。
```

- [ ] **Step 3: "设计与实施文档" 段追加 Phase 4d 链接**

```markdown
- Phase 4d 设计稿：[`docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`](docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md)
- Phase 4d 实施计划：[`docs/superpowers/plans/2026-04-30-phase4d-vintage.md`](docs/superpowers/plans/2026-04-30-phase4d-vintage.md)
- Phase 4d UAT 记录：[`docs/superpowers/notes/2026-04-30-phase4d-vintage-uat.md`](docs/superpowers/notes/2026-04-30-phase4d-vintage-uat.md)
```

- [ ] **Step 4: 跑全套验证**

```bash
.venv/bin/xs-abi schema lint        # OK 6 域 19 metric
.venv/bin/xs-abi data verify         # 49/49
pytest 2>&1 | tail -3                 # 全过
```

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs(phase4d): README 更新 + 顶部进度 4d ✓ + 文档链接"
```

---

## Self-Review

- ✅ Spec coverage:
  - §3 SQL 语义 → Task 1（_vintage_builder）+ Task 2-4（3 composer 实跑）
  - §4 metric 详细定义 → Task 5（YAML）
  - §5 heatmap → Task 7
  - §6 vintage_view → Task 9
  - §7 Planner prompt → Task 10
  - §8 排期 D1-D4 → Tasks 1-12 串行 + 并行
  - §9 风险 #1 性能 → Task 2 测试中实跑验证
  - §9 风险 #2 MOB 边界 → Task 1 测试 + Task 5 业务规则
  - §11 排除（charged_off / region / Critic）— 全部不在 plan 中

- ✅ Type consistency: VintageSpec / build_vintage_sql 在 Task 1 定义，Task 2/3/4 一致使用；heatmap option 在 Task 7 定义，Task 8 viz_picker rule 间接调用，Task 9 vintage_view 直接 import _heatmap_option

- ✅ Placeholders: 0 个 TBD/TODO

## 关键风险点（执行时注意）

1. **Cumulative ever delinquent SQL 性能**（spec 风险 #1）— Task 2 第一次跑要计时；> 2s 时考虑预计算或限制数据量
2. **MOB=0 是否纳入**（spec 风险 #2）— builder 默认 BETWEEN 0 AND 24 含 0；Task 1 测试 + Task 5 business_rules 都明确
3. **manifest verify 路径**（Task 6）— vintage 不能用现有 verify.py 单 cell 路径，需修 verify.py 加 vintage_* 分支
4. **Frontend `_heatmap_option` 的 selected_segment 参数**（Task 7/9）— `build_echart_option` 接口不支持 kwargs，vintage_view 直接 import `_heatmap_option` 调用以传 selected_segment

## 推荐执行节奏

主线（关键路径）：Task 1 → 2 → 3 → 4 → 5 → 6 → 11 → 12
副线（可并行）：Task 7（与 1-4 并行）、Task 8（依赖 7）、Task 9（依赖 7）、Task 10（依赖 9 + 7）

约 3-4 工作日，1 人并行可压到 3 天（spec §8.1 排期）。
