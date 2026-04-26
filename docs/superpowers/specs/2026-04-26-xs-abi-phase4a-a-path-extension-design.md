# XS_ABI Phase 4a 设计稿 · A 路径扩展（GROUP BY + 时间序列 + 二维交叉）

- **版本**：1.0
- **日期**：2026-04-26
- **范围**：扩展 Phase 3 的 SQL Composer A 路径，支持时间维度 + 1 个分类维度 + 二维交叉
- **依据**：Phase 3 设计稿 `2026-04-25-xs-abi-phase3-llm-design.md` §11 Phase 4 边界；UAT 报告 `docs/superpowers/notes/2026-04-25-phase3-uat.md`
- **预算**：2-3 天

---

## 0. 摘要（TL;DR）

Phase 3 的 A 路径只支持 scalar SQL（一个数）和 `overdue_rate_m3` 一个特例的月度趋势变体。用户问 "近 3 个月放款情况" 仅返回 1 个 KPI——不是数据问题，是 A 模板太窄。

Phase 4a 把 6 个治理 metric 全部升级到支持：

1. 单维趋势（按 month / quarter）
2. 单维分类拆分（按 product_type / channel / region 之一）
3. 二维交叉（month × 分类 → multi-line；分类 × 分类 → stacked bar）

实现方式：每个 metric 一个 `xs_abi/data/metrics/<name>.py` 薄模块（~10 LOC），共享 `_build_sql` helper（~80 LOC）；不支持的组合抛 `UnsupportedDimensions`，orchestrator 捕获后降级 C 路径。

`xs_abi/data/metric_sql.py` 改成 compat shim，manifest/verify 接口零改动。

---

## 1. 范围与目标

### 1.1 Phase 3 vs Phase 4a 能力差异

| 用户问句 | Phase 3 | Phase 4a |
|---|---|---|
| "在贷余额" | A scalar ✓ | A scalar ✓ |
| "M3+ 月度趋势" | A 趋势 ✓（手写特例） | A 趋势 ✓（统一 builder）|
| **"近 3 个月放款情况"** | A 退化 scalar ❌ | A 趋势 line chart ✓ |
| **"渠道级 M3+ 趋势"** | A 退化 scalar ❌ | A multi-line（channel × month）✓ |
| **"在贷余额按产品类型拆"** | A 退化 scalar ❌ | A bar chart（product_type）✓ |
| "客户老王" / 全自由问句 | C 路径 | C 路径（无变化）|
| **A 不支持的组合**（如 KS 按渠道拆）| Composer 报错 ❌ | **降级 C 路径** + 前端"未治理"徽标 ✓ |

### 1.2 范围 L2

- ✅ 6 个 metric 各自的：scalar / 时间序列 / 1 维分类 / 二维交叉
- ✅ 共享 `_build_sql` builder（per-metric 仅声明 SPEC）
- ✅ 不支持组合 → `UnsupportedDimensions` → C 路径降级
- ✅ Viz Picker 加 multi-line / stacked-bar 规则
- ✅ ChromaDB 索引按 yml mtime 自动失效

### 1.3 不做（推到 Phase 4 后续子阶段）

- ❌ Validator / Refiner（Phase 4b：救活 C 路径）
- ❌ Value Linker 独立 agent（Phase 4d）
- ❌ Golden SQL 库分层检索（Phase 4c）
- ❌ Benchmark 30 题评测集（Phase 4c）
- ❌ Critic / Clarifier 反问（Phase 4d）
- ❌ 语义层扩到 12-15 metric（Phase 4e）
- ❌ 任意 N 维 GROUP BY / 全通用 SQL builder（被 L2 拒绝）

### 1.4 验收

| 项 | 目标 |
|---|---|
| `pytest` | ~230 tests 全绿（185 现有 + ~45 新）|
| `pytest -m llm_real` 5 cassette | 全绿（A 路径变 multi-line/bar 仍 path=A）|
| `test_data_verify.py` | 全绿（manifest 比对值不漂移）|
| 用户 "近 3 个月放款情况" | 返回 3 行 line chart |
| 用户 "渠道级 M3+ 趋势" | 返回 channel × month 的 multi-line |
| 用户 "在贷余额按产品类型拆" | 返回 3 行 bar chart |
| 不支持组合（如 region for approval_rate）| 路径降级 C，前端显示"未治理"|
| 工作量 | 2-3 天 |

---

## 2. 架构 + 文件改动

```
xs_abi/data/
├── metric_sql.py                    # MODIFY: 简化为 compat shim
└── metrics/                         # NEW
    ├── __init__.py                  # 导出 COMPOSERS dict
    ├── _builder.py                  # 共享 build_sql + MetricSpec
    ├── overdue_rate_m3.py
    ├── new_loan_amount.py
    ├── principal_balance.py
    ├── approval_rate.py             # 特殊：dwd_loan_apply 表
    ├── model_v2_ks.py               # 特殊：valid_dimensions 为空
    └── collection_recovery_rate.py  # 特殊：dwd_collection_case 表

xs_abi/agents/sql_composer.py        # MODIFY: compose_a 改 dispatch
xs_abi/agents/orchestrator.py        # MODIFY: 捕 UnsupportedDimensions → 降级 C
xs_abi/agents/viz_picker.py          # MODIFY: 加 multi-line / stacked-bar 规则
xs_abi/app/api.py                    # MODIFY: _get_vector_store 加 mtime 检测

tests/
├── test_data_metrics_builder.py     # NEW: ~15 builder 单元
├── test_data_metrics_*.py           # NEW: 每 metric 一个文件，3-4 测试
├── test_data_metrics_compat.py      # NEW: ~6 shim 兼容
├── test_agents_orchestrator.py      # MODIFY: +2 降级测试
├── test_agents_viz_picker.py        # MODIFY: +4 multi-line/stacked
└── test_data_verify.py              # 不变（回归保护）
```

---

## 3. 共享 builder + per-metric 模块

### 3.1 `MetricSpec` dataclass + `build_sql` 函数

```python
# xs_abi/data/metrics/_builder.py
from dataclasses import dataclass
from xs_abi.agents.state import ParsedIntent


@dataclass(frozen=True)
class MetricSpec:
    name: str
    table: str
    agg_expr: str                              # SUM(...) / NULLIF(SUM(...), 0) 等
    default_where: tuple[str, ...] = ()
    time_col: str = "stat_date"
    valid_filter_keys: tuple[str, ...] = ()
    valid_dimensions: tuple[str, ...] = ()


class UnsupportedDimensions(Exception):
    """metric 不支持 intent 要求的维度组合 — orchestrator 捕获后降级 C 路径."""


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

    # 2. 分类维度（dedupe，过滤 time_col / 已用 filter）
    used_filter_keys = set(intent.filters.keys())
    for dim in intent.dimensions:
        if dim in (spec.time_col, "stat_date"):
            continue  # 时间维度已走 granularity
        if dim in used_filter_keys:
            continue  # filter 赢，dimension 忽略
        if dim not in spec.valid_dimensions:
            raise UnsupportedDimensions(f"{spec.name} 不支持按 {dim} 拆分")
        selects.append(dim)
        group_cols.append(dim)

    # 3. 主聚合表达式（永远在最后一列）
    selects.append(f"{spec.agg_expr} AS {spec.name}")

    # 4. WHERE 子句（业务 filter，时间相关一律走 time_range / granularity 不在这里出现）
    wheres = list(spec.default_where)
    for k, v in intent.filters.items():
        if k not in spec.valid_filter_keys:
            raise UnsupportedDimensions(f"{spec.name} 不支持过滤 {k}")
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

### 3.2 装配规则汇总

| Intent 字段 | 影响 |
|---|---|
| `granularity=month` | `SELECT strftime(time_col,'%Y-%m') AS month + GROUP BY month + ORDER BY month` |
| `granularity=quarter` | DuckDB-flavored quarter + GROUP BY |
| `dimensions=[X]` 且 X ∈ valid_dimensions | `SELECT X + GROUP BY X` |
| `dimensions=[X]` 不在白名单 | `raise UnsupportedDimensions` |
| `filters={k:v}` 且 k ∈ valid_filter_keys | `WHERE k='v'` |
| `filters={k:v}` 不在白名单 | `raise UnsupportedDimensions` |
| `time_range={start,end}` start==end | `WHERE time_col = DATE 'x'` |
| `time_range={start,end}` start<end | `WHERE time_col BETWEEN ... AND ...` |
| filter 与 dimension 同列 | filter 赢，dimension 忽略 |
| `time_range=None` 且 `granularity=None` | 无时间约束（用于 KS 历史平均等场景）|

### 3.3 典型 per-metric 模块

```python
# xs_abi/data/metrics/overdue_rate_m3.py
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

---

## 4. 6 个 metric SPEC 一览

| metric | table | time_col | valid_filter_keys | valid_dimensions | 备注 |
|---|---|---|---|---|---|
| `overdue_rate_m3` | dws_loan_daily_snapshot | stat_date | product_type / channel / region | product_type / channel / region | default_where 排核销 |
| `principal_balance` | dws_loan_daily_snapshot | stat_date | product_type / channel / region | product_type / channel / region | 同上 |
| `new_loan_amount` | dws_loan_daily_snapshot | **disbursement_date** | product_type / channel / region | product_type / channel / region | default_where 含 `stat_date = disbursement_date` |
| `approval_rate` | **dwd_loan_apply** | apply_date | product_type / channel | product_type / channel | agg 排除 PENDING；apply 表无 region |
| `model_v2_ks` | dws_model_monitor_daily | stat_date | model_name | （空）| KS 不可拆维度，按渠道拆等 → 降级 C |
| `collection_recovery_rate` | **dwd_collection_case** | enter_date | enter_stage | enter_stage | enter_stage 既是 filter 也是 dim |

### 4.1 `approval_rate` agg_expr

```
SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0
/ NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
```

### 4.2 `collection_recovery_rate` agg_expr

```
AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)
```

### 4.3 `model_v2_ks` 默认 model_name

不在 `default_where` 写死 model_name —— 否则与用户显式 filter 冲突。Phase 4a 行为：用户没传 `model_name` filter 时，SQL 跨所有模型聚合（结果可能与"v2 KS"语义不符，但不会出错）。Planner LLM 在 prompt 引导下应主动填 `filters.model_name="model_v2"`。Phase 4e 加入 metric-level "default_filters" 概念后再修。

---

## 5. Orchestrator 路由：A → C 降级

### 5.1 修改的节点

`xs_abi/agents/orchestrator.py::_make_composer_node`：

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
                    rationale = f"A 不支持 → 降级 C · {rationale}"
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
                        "degraded": state.sql_path == "C" and "降级" in rationale},
            ))
        except Exception as e:  # noqa: BLE001
            state.execution_error = f"Composer failed: {e}"
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=int((time.time() - t0) * 1000),
                status="failed", summary=str(e),
            ))
        return state
    return node
```

### 5.2 前端契约影响（零改动）

- `QueryResult.path = "C"`（降级后变 C），`certified = false` → 前端"未治理"徽标自动显示（Phase 2 已实现）
- `agent_trace[Composer].summary` 含 "A 不支持 → 降级 C · ..." → 用户右侧轨迹看到原因
- `detail.degraded = True` → 留给后续 UI 增强用，Phase 4a 不消费

### 5.3 新增测试

- `test_orchestrator_a_path_unsupported_dim_falls_back_to_c` — metric=overdue_rate_m3 + dimensions=["age_group"] → path="C"
- `test_orchestrator_a_path_unknown_metric_still_fatal` — linked.name="not_in_composers" → execution_error

---

## 6. Viz Picker 适配

### 6.1 新规则（在 `_try_rules` 末尾追加）

| 结果形态 | 列模式 | 行数 | chart_type |
|---|---|---|---|
| 单维趋势 | `[time, value]` | ≤24 | line（已支持，无变化）|
| 分类拆分 | `[category, value]` | ≤10 | bar（已支持，无变化）|
| **二维交叉时间** | `[time, category, value]` | ≤50 | **multi-line**（新）|
| **二维交叉分类** | `[cat1, cat2, value]` | ≤30 | **stacked bar**（新）|

### 6.2 multi-line option 形态

```python
def _multi_line_option(columns: list[str], rows: list[list]) -> dict:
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
```

### 6.3 stacked bar option 形态

```python
def _stacked_bar_option(columns: list[str], rows: list[list]) -> dict:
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
```

### 6.4 新增 4 个测试

- `test_multi_line_for_time_x_categorical` — 输入 `[month, product_type, value]` 9 行 → multi-line
- `test_stacked_bar_for_two_categoricals` — 输入 `[product_type, channel, value]` 12 行 → stacked
- `test_multi_line_too_many_rows_falls_back_to_table` — 60 行 → table
- `test_3col_no_time_no_category_match_falls_back_to_table` — 边界

---

## 7. 杂项决策

### 7.1 相对时间表达 ("近 3 个月")

Planner LLM 已在 Phase 3 处理。Phase 4a 不改 Planner prompt。

- 默认相对**今天**（`datetime.utcnow()`），不是数据末日。
- 若 `time_range.end > 数据 max(stat_date)`：builder 不做处理，SQL 自然返回部分数据；UI 照实显示。

### 7.2 ChromaDB yml-mtime 自动失效

`xs_abi/app/api.py::_get_vector_store` 增量改动：

```python
def _get_vector_store():
    from xs_abi.llm.vector_store import VectorStore
    store = VectorStore(persist_dir=Path("data/chroma"))

    semantic_dir = Path("semantic/models")
    yml_mtime = max(
        p.stat().st_mtime
        for p in semantic_dir.glob("*.yml")
        if not p.name.startswith("._")
    )
    stamp = Path("data/chroma/.semantic-mtime")
    needs_reindex = (
        store.count_metrics() == 0
        or not stamp.exists()
        or float(stamp.read_text().strip()) < yml_mtime
    )
    if needs_reindex:
        store.index_semantic_layer(load_directory(semantic_dir))
        stamp.write_text(str(yml_mtime))
    return store
```

### 7.3 metric_sql.py compat shim

```python
# xs_abi/data/metric_sql.py（Phase 4a 后）
"""向后兼容 manifest/verify 的 lambda 字典。

实际 SQL 拼装委托给 xs_abi.data.metrics.COMPOSERS — 单一 SOT.
"""
from __future__ import annotations
from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS


def _filters_to_intent(name: str, filters: dict) -> ParsedIntent:
    """把 Phase 1 manifest/verify 用的 filters dict 转成 ParsedIntent."""
    import calendar
    business = {k: v for k, v in filters.items()
                if k not in ("stat_date", "month", "enter_stage")}
    tr: dict[str, str] | None = None
    if "stat_date" in filters:
        d = filters["stat_date"]
        tr = {"start": d, "end": d}
    elif "month" in filters:
        m = filters["month"]  # 'YYYY-MM'
        y, mn = m.split("-")
        last = calendar.monthrange(int(y), int(mn))[1]
        tr = {"start": f"{m}-01", "end": f"{m}-{last:02d}"}  # 真实月末（DuckDB 拒 02-31）
    if "enter_stage" in filters:
        business["enter_stage"] = filters["enter_stage"]
    return ParsedIntent(metrics=[name], filters=business, time_range=tr)


def _scalar_sql(name: str, filters: dict) -> str:
    return COMPOSERS[name](_filters_to_intent(name, filters))


METRIC_SQL = {
    name: (lambda f, _n=name: _scalar_sql(_n, f))
    for name in COMPOSERS
}
```

注意：原 Phase 1 SQL 用 `strftime(stat_date,'%Y-%m')='2026-03'` 形态。新 builder 的等价形态是 `stat_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'`——**SQL 文本变了但语义等价**。`test_data_verify.py` 比的是结果数值（带 tolerance），不会破。

### 7.4 Phase 4a 不做（明确边界）

- ❌ Validator / Refiner（Phase 4b）
- ❌ Value Linker 独立 agent（Phase 4d）
- ❌ Golden SQL 库 / Benchmark（Phase 4c）
- ❌ Critic / Clarifier（Phase 4d）
- ❌ 语义层扩到 12-15 metric（Phase 4e）
- ❌ 任意 N 维通用 builder（被 L2 决策拒绝）
- ❌ 改 Planner prompt（保 Phase 3 行为）
- ❌ 改 metric_sql.py 在 manifest/verify 路径下生成的 expected 数值（保不变）

---

## 8. 测试金字塔

| 层 | 数量 | 内容 |
|---|---|---|
| Builder 单元 (`test_data_metrics_builder.py`) | ~15 | scalar / month / quarter / dim / 2D / filter+dim 同列 / UnsupportedDimensions / time_col 覆盖 |
| Per-metric 单元 (`test_data_metrics_<n>.py`) | 6 × 3-4 = ~22 | 每 metric: scalar 复刻 / 时间序列 / 一维拆分 / 二维交叉 |
| Compat shim (`test_data_metrics_compat.py`) | ~6 | filters dict → 与 Phase 1 lambda 数值等价（用 manifest expected） |
| Orchestrator 集成 (test_agents_orchestrator.py +) | +2 | unsupported_dim_falls_back_to_c / unknown_metric_still_fatal |
| Viz Picker 集成 (test_agents_viz_picker.py +) | +4 | multi-line / stacked / 反例 ×2 |
| 既有回归 | 全部 185 | 不破 test_data_verify / test_app_e2e / orchestrator |
| **总计** | **~234** | mock，秒级 |

---

## 9. 风险与未决

### 9.1 主要风险

| 风险 | 缓解 |
|---|---|
| compat shim 在 manifest/verify 路径产出数值漂移 | `test_data_verify` 已用 manifest tolerance 比对，漂移直接红 |
| LLM 在 dimensions 字段幻觉加不存在的列（如 `age_group`）| `valid_dimensions` 白名单 → UnsupportedDimensions → 降级 C |
| viz multi-line / stacked 的 None 单元格（数据缺月）| ECharts 接受 null（line 自动断线，bar 默认 0）|
| chroma `.semantic-mtime` 文件被 git 跟踪 | `.gitignore` 含 `data/chroma/`（自动覆盖）|
| `quarter` 的 DuckDB 语法平台兼容 | 本机 1.1+ 验证 `EXTRACT(QUARTER FROM ...)` 工作正常（产出 `2026-Q1` 形态）|

### 9.2 未决

- **`region` 维度数据稀疏**：mock 数据是否各 region 都有≥30 行？影响 viz 三列时的 stacked bar 可读性。Phase 4a 不调，UAT 看实际效果再定。
- **二维交叉的列顺序约定**：`[time, dim, value]` vs `[dim, time, value]`？决定 viz 选 multi-line 还是 grouped bar。Phase 4a 约定 builder 输出固定 `[granularity_col, dim_col, agg]` 顺序（time 永远在前）。

---

## 10. 决策摘要

| 编号 | 决策 |
|---|---|
| P4a-01 | 范围 L2：time + 1 categorical + 二维交叉 |
| P4a-02 | 实现：方案 C Hybrid — per-metric 薄函数 + 共享 `_build_sql` |
| P4a-03 | 不支持组合 → `UnsupportedDimensions` → orchestrator 降级 C 路径 |
| P4a-04 | metric_sql.py 改 compat shim（manifest/verify 接口零改动）|
| P4a-05 | 6 metric SPEC 见 §4 表 |
| P4a-06 | viz: 3 列时间序列 → multi-line；3 列分类 → stacked bar |
| P4a-07 | ChromaDB 索引按 yml mtime 自动失效 |
| P4a-08 | "近 3 个月" 相对今天，partial data 不修补 |
| P4a-09 | metric 数量保 6（扩到 12-15 → Phase 4e）|
| P4a-10 | 工作量 2-3 天 |

---

## 11. 开发里程碑

| 天 | 内容 | 验收 |
|---|---|---|
| Day 1 上午 | `_builder.py` + 6 个 per-metric 模块 + Builder 单元测试（~15）+ per-metric 单元测试（~22）| 单测全绿 |
| Day 1 下午 | `metric_sql.py` 改 shim + compat 测试 + 跑 `test_data_verify` 回归 | manifest/verify 全绿 |
| Day 2 上午 | orchestrator `UnsupportedDimensions` 路由 + 单测 + chroma mtime 检测修复 | orchestrator 测试全绿 |
| Day 2 下午 | viz_picker multi-line + stacked-bar + 单测 | viz 测试全绿 |
| Day 3 | UAT 重跑 10 题 + 用户那个 "近 3 个月放款" 验证 + README 更新 | 用户验证 ≥ 8/10 通过 |

---

## 12. 与 Phase 4 后续子阶段的边界

| 子阶段 | 范围 | 依赖 |
|---|---|---|
| **4a (本稿)** | A 路径扩展（GROUP BY + 时间序列 + 二维交叉）| Phase 3 |
| **4b** | Validator + Refiner（救活 C 路径，4 层校验 + 3 轮 retry）| Phase 3 |
| **4c** | Benchmark 30 题 + Golden SQL 库分层检索 | 4a + 4b |
| **4d** | Clarifier 反问 + Value Linker 独立 agent + Critic | 4a |
| **4e** | 语义层扩 4 → 12-15 metric | 4a + 4d |

每个子阶段独立交付一个可 demo 的能力，不强行串行。

---

*—— Phase 4a 设计稿 END ——*
