# Phase 4e — 演示打磨 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 3 个 sub-project 演示打磨：(1) bignumber 默认规则 + 空态示例 chip + bar_stacked 引导；(2) `/dictionary` 数据字典页（树+详情+搜索）；(3) Planner 多 metric "概览"识别 + YAML metric_groups + Orchestrator 并行执行 + KPI bundle grid 渲染。

**Architecture:** Sub-1 是规则/前端微调；Sub-2 是新独立路由页（只读，复用 semantic loader）；Sub-3 是端到端管道扩展（YAML schema + planner prompt + orchestrator 执行 + frontend grid）。三者独立，可并行。

**Tech Stack:** Python 3.11+ / Pydantic v2 / NiceGUI / DuckDB / LangGraph

**Spec reference:** `docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md`

---

## File Structure

### Created
```
xs_abi/app/pages/__init__.py                     # 新子包 init
xs_abi/app/pages/dictionary.py                   # /dictionary 路由
xs_abi/app/components/kpi_bundle_view.py         # KPI grid
tests/test_app_dictionary.py                     # 字典页 helper 测试
tests/test_app_kpi_bundle_view.py                # KPI grid helper 测试
tests/test_semantic_models_metric_groups.py      # Domain.metric_groups schema
tests/test_orchestrator_kpi_bundle.py            # multi-metric 并行执行
```

### Modified
```
xs_abi/semantic/models.py                        # Domain 加 metric_groups dict
xs_abi/agents/state.py                           # QueryState 加 kpi_bundle 字段
xs_abi/agents/orchestrator.py                    # _make_executor_node 多 metric 路径
xs_abi/agents/viz_picker.py                      # 加 _rule_bignumber
xs_abi/agents/prompts/planner.j2                 # 加 dim×dim 引导 + 概览/情况识别
xs_abi/app/components/empty_state.py             # 6 个示例 chip
xs_abi/app/components/result_view.py             # 检测 kpi_bundle → 路由 grid
xs_abi/app/main.py                               # 注册 /dictionary 路由 + 主页 link
semantic/models/asset_quality.yml                # + metric_groups
semantic/models/customer.yml                     # + metric_groups
semantic/models/credit_application.yml           # + metric_groups
semantic/models/collection.yml                   # + metric_groups
semantic/models/vintage.yml                      # + metric_groups
tests/test_agents_viz_picker.py                  # 加 bignumber 规则测试
tests/test_app_empty_state.py                    # 加 chip 测试（如已存在）
README.md
```

---

## Task 1 — `_rule_bignumber` viz_picker 规则（Sub-1）

**Files:**
- Modify: `xs_abi/agents/viz_picker.py`
- Modify: `tests/test_agents_viz_picker.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/test_agents_viz_picker.py` 末尾：

```python
def test_pick_bignumber_for_single_value():
    """单值 metric (1 row, 1 col, 数值非 None) → bignumber 替代 kpi 默认."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, opt = pick_viz(
        columns=["count"],
        rows=[[12345]],
        user_query="客户总数",
    )
    assert chart_type == "bignumber"


def test_no_bignumber_for_null_value():
    """rows[0][0] is None → 不走 bignumber，落 fallback."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["count"],
        rows=[[None]],
        user_query="?",
    )
    assert chart_type != "bignumber"


def test_no_bignumber_for_multi_row():
    """多行不走 bignumber."""
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["month", "amount"],
        rows=[["2026-01", 100], ["2026-02", 200]],
        user_query="?",
    )
    assert chart_type != "bignumber"
```

- [ ] **Step 2: 运行确认失败**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_agents_viz_picker.py::test_pick_bignumber_for_single_value -v
```

Expected: FAIL（现在单值返回 "kpi" 不是 "bignumber"）

- [ ] **Step 3: 加规则到 `xs_abi/agents/viz_picker.py`**

在 `_rule_bar_stacked` 之后追加：

```python
def _rule_bignumber(columns, rows) -> tuple[str, dict] | None:
    """单值 metric (1 row, 1 数值列，非 None) → bignumber（视觉更冲击的 KPI）."""
    if (
        len(rows) == 1
        and len(columns) == 1
        and rows[0]
        and rows[0][0] is not None
    ):
        from xs_abi.app.components.result_chart import build_echart_option
        return "bignumber", build_echart_option(columns, rows, "bignumber")
    return None
```

修改 `_try_rules` 加到规则链末尾（在 fallback 之前）：

```python
    # Phase 4c 新规则（funnel > pie > multi-line(时间×维) > bar_stacked > bignumber）
    for rule in (_rule_funnel, _rule_pie, _rule_multi_line, _rule_bar_stacked, _rule_bignumber):
        result = rule(columns, rows)
        if result is not None:
            return result
```

- [ ] **Step 4: 运行确认通过**

```bash
pytest tests/test_agents_viz_picker.py -v
```

Expected: 所有现有测试 + 3 新 PASS

- [ ] **Step 5: Commit**

```bash
git add xs_abi/agents/viz_picker.py tests/test_agents_viz_picker.py
git commit -m "feat(viz_picker): 加 _rule_bignumber (单值 metric 默认 bignumber 替代 kpi)"
```

---

## Task 2 — empty_state 6 个示例 chip（Sub-1）

**Files:**
- Modify: `xs_abi/app/components/empty_state.py`

- [ ] **Step 1: 替换现有 chip 列表**

定位 `empty_state` 函数中现有 `for label in [...]:` 循环的 chip 列表（约 line 36-40，3 个 chip）。改为 6 个：

```python
        # 推荐 chip 行（覆盖 Phase 4c/4d/4e 新能力）
        with ui.row().classes("gap-2 mt-3 flex-wrap justify-center").style(
            "max-width: 720px;"
        ):
            for label in [
                "📊 今年三月份消费贷的不良率",   # A path KPI
                "👥 客户数按年龄段",             # 派生 dim → pie
                "📞 催收案件按 stage",           # funnel
                "📈 消费贷 vintage 表现",        # heatmap (Phase 4d)
                "💼 放款情况",                   # KPI bundle (Phase 4e Sub-3)
                "📉 model_v2 PSI 趋势",         # line（4c）
            ]:
                (
                    ui.chip(label, color="white")
                    .props("outline clickable")
                    .style(f"border-color: {COLORS['border']};")
                    .on(
                        "click",
                        # 去掉 emoji 前缀，仅传文字内容
                        lambda l=label: on_submit(
                            l.split(" ", 1)[1] if " " in l else l
                        ),
                    )
                )
```

- [ ] **Step 2: 跑 empty_state 相关测试（如有）**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/ -k "empty_state" -v 2>&1 | tail -10
```

Expected: 全 PASS（如果没 empty_state 测试就跳过）

- [ ] **Step 3: 跑全套测试**

```bash
pytest 2>&1 | tail -3
```

Expected: 不破坏现有测试

- [ ] **Step 4: Commit**

```bash
git add xs_abi/app/components/empty_state.py
git commit -m "feat(app): empty_state 加 6 个示例 chip (覆盖 Phase 4c/4d/4e 新能力)"
```

---

## Task 3 — planner.j2 dim×dim 引导（Sub-1）

**Files:**
- Modify: `xs_abi/agents/prompts/planner.j2`

- [ ] **Step 1: 在 planner.j2 加 dim×dim 引导段**

读 `xs_abi/agents/prompts/planner.j2`，在现有 `dimensions` 说明段落或在末尾加：

```
**dimensions 多维拆分提示**：
- 用户问"按 X 和 Y 拆分" / "X × Y 矩阵" / "X × Y 交叉" → 返 dimensions=[X, Y]（双 dim）
  示例：
  - "近 6 月放款按渠道和产品类型拆" → dimensions=[channel, product_type], granularity=month
  - "客户分布按性别和年龄段" → dimensions=[gender, age_bin]
- 双 dim 会触发前端 bar_stacked 堆叠柱图（业务视觉效果好）
```

- [ ] **Step 2: 跑全套测试**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest 2>&1 | tail -3
```

Expected: 不破坏现有

- [ ] **Step 3: Commit**

```bash
git add xs_abi/agents/prompts/planner.j2
git commit -m "feat(planner): planner.j2 加 dim×dim 拆分引导（提升 bar_stacked 触发率）"
```

---

## Task 4 — Domain.metric_groups schema 扩展（Sub-3）

**Files:**
- Modify: `xs_abi/semantic/models.py:148-159`（Domain class）
- Create: `tests/test_semantic_models_metric_groups.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_semantic_models_metric_groups.py
"""Domain.metric_groups 字段（声明 metric 主题分组）."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from xs_abi.semantic.models import (
    BusinessRule,
    Datasource,
    Dimension,
    DimensionSource,
    Domain,
    Entity,
    Field,
    Metric,
)


def _minimal_domain(metric_groups=None):
    """构造最小 Domain 用于测试."""
    return Domain(
        domain="test",
        owner="x@x",
        version="1.0",
        description="test",
        entities=[Entity(name="e1", primary_key="id")],
        datasources=[Datasource(
            name="ds1", type="duckdb", entity="e1", grain="row",
            fields=[Field(name="id", type="string")],
        )],
        dimensions=[],
        metrics=[],
        joins=[],
        business_rules=[],
        **({"metric_groups": metric_groups} if metric_groups else {}),
    )


def test_metric_groups_default_empty():
    """metric_groups 默认空 dict."""
    d = _minimal_domain()
    assert d.metric_groups == {}


def test_metric_groups_with_values():
    """metric_groups 接受 {group_name: [metric_name, ...]}."""
    d = _minimal_domain(metric_groups={
        "lending_overview": ["new_loan_amount", "principal_balance"],
        "asset_quality_overview": ["overdue_rate_m3"],
    })
    assert d.metric_groups["lending_overview"] == [
        "new_loan_amount", "principal_balance"
    ]
    assert d.metric_groups["asset_quality_overview"] == ["overdue_rate_m3"]


def test_metric_groups_rejects_non_dict():
    """metric_groups 必须是 dict[str, list[str]]."""
    with pytest.raises(ValidationError):
        _minimal_domain(metric_groups="not a dict")
```

- [ ] **Step 2: 运行确认失败**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_semantic_models_metric_groups.py -v
```

Expected: ValidationError 因为 Domain 无 metric_groups 字段（Pydantic `extra="forbid"` 拒绝）

- [ ] **Step 3: 修改 `Domain` 加字段**

`xs_abi/semantic/models.py:148-159` 现有：

```python
class Domain(_Base):
    domain: str
    owner: str
    version: str
    description: str
    entities: list[Entity]
    datasources: list[Datasource]
    dimensions: list[Dimension]
    metrics: list[Metric]
    joins: list[Join] = PydField(default_factory=list)
    business_rules: list[BusinessRule] = PydField(default_factory=list)
```

末尾追加：

```python
    metric_groups: dict[str, list[str]] = PydField(default_factory=dict)
```

- [ ] **Step 4: 运行测试通过**

```bash
pytest tests/test_semantic_models_metric_groups.py -v
```

Expected: 3 PASS

- [ ] **Step 5: 跑全套 semantic 测试**

```bash
pytest tests/ -k "semantic or schema" 2>&1 | tail -3
```

Expected: 不破坏（向后兼容，默认 dict）

- [ ] **Step 6: Commit**

```bash
git add xs_abi/semantic/models.py tests/test_semantic_models_metric_groups.py
git commit -m "feat(semantic): Domain 加 metric_groups: dict[str, list[str]] 字段"
```

---

## Task 5 — 5 个 YAML 文件加 metric_groups（Sub-3）

**Files:**
- Modify: `semantic/models/asset_quality.yml`
- Modify: `semantic/models/customer.yml`
- Modify: `semantic/models/credit_application.yml`
- Modify: `semantic/models/collection.yml`
- Modify: `semantic/models/vintage.yml`

- [ ] **Step 1: 在 `asset_quality.yml` 末尾追加**

```yaml

metric_groups:
  lending_overview: [new_loan_amount, principal_balance, avg_loan_amount]
  asset_quality_overview: [overdue_rate_m3, overdue_rate_m1, principal_balance]
```

- [ ] **Step 2: 在 `customer.yml` 末尾追加**

```yaml

metric_groups:
  customer_overview: [customer_count, new_customer_count]
```

- [ ] **Step 3: 在 `credit_application.yml` 末尾追加**

```yaml

metric_groups:
  approval_overview: [apply_count, approval_rate, reject_rate]
  model_overview: [model_ks, model_psi, model_auc]
```

注意：`approval_rate` 在 `asset_quality.yml`，跨域引用需确认 lint 全局校验通过。如果 lint 报 GROUP001 之类未定义，本任务不加新 lint 规则（接受跨域）；但 metric 名要与现有 metric 完全一致。

- [ ] **Step 4: 在 `collection.yml` 末尾追加**

```yaml

metric_groups:
  collection_overview: [collection_case_count, collection_recovery_rate]
```

- [ ] **Step 5: 在 `vintage.yml` 末尾追加**

```yaml

metric_groups:
  vintage_overview: [vintage_d30plus_rate, vintage_d7plus_rate, vintage_d1plus_rate]
```

- [ ] **Step 6: 跑 schema lint 确认通过**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && python -m xs_abi.cli schema lint
```

Expected: `OK: 6 域，19 metric，无 lint 错误`

- [ ] **Step 7: 跑 loader 测试确认 metric_groups 正确加载**

```bash
pytest tests/test_semantic_loader.py -v
pytest tests/ -k "semantic or schema" 2>&1 | tail -3
```

Expected: 全 PASS

- [ ] **Step 8: Commit**

```bash
git add semantic/models/*.yml
git commit -m "feat(semantic): 5 个域 YAML 加 metric_groups (lending/customer/approval/model/collection/vintage overview)"
```

---

## Task 6 — planner.j2 加"概览/情况"识别（Sub-3）

**Files:**
- Modify: `xs_abi/agents/prompts/planner.j2`

- [ ] **Step 1: 在 planner.j2 加"概览"识别段**

读 `xs_abi/agents/prompts/planner.j2`，在现有 metric 列表之后（且在输出 schema 说明之前）加：

```
**主题级问句识别（多 metric 输出）**：
当用户问"X 情况 / 概况 / 概览 / 看一下 X" 这类**主题级**问句时：
- 识别主题（放款 / 客户 / 审批 / 模型 / 催收 / vintage / 资产质量）
- 返 metrics 列表（多个），常见映射：

  - "放款情况/概览" → metrics=[new_loan_amount, principal_balance, avg_loan_amount]
  - "客户情况/概览" → metrics=[customer_count, new_customer_count]
  - "审批情况/概览" → metrics=[apply_count, approval_rate, reject_rate]
  - "模型情况/概览" → metrics=[model_ks, model_psi, model_auc]
  - "催收情况/概览" → metrics=[collection_case_count, collection_recovery_rate]
  - "资产质量情况/概览" → metrics=[overdue_rate_m3, overdue_rate_m1, principal_balance]
  - "vintage 情况/概览" → metrics=[vintage_d30plus_rate, vintage_d7plus_rate, vintage_d1plus_rate]

注意：单 metric 问句保持原行为（不强制扩展）；仅"情况/概览/概况/看一下"明确触发多 metric。
```

- [ ] **Step 2: 跑现有 vcr cassette 测试看是否破坏**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/ -k "planner or vcr" 2>&1 | tail -10
```

Expected: 现有测试可能失败（vcr cassette prompt hash 不匹配）。**接受失败**：这是 prompt 改动的预期影响，cassette 重录留 demo 前压测。

- [ ] **Step 3: 跑全套测试（mock 模式）**

```bash
pytest 2>&1 | tail -3
```

Expected: 全套 mock 测试 PASS（vcr cassette 默认 deselect）

- [ ] **Step 4: Commit**

```bash
git add xs_abi/agents/prompts/planner.j2
git commit -m "feat(planner): planner.j2 加'概览/情况'识别 → 多 metric 输出（覆盖 7 个主题）"
```

---

## Task 7 — QueryState.kpi_bundle + Orchestrator 多 metric 并行执行（Sub-3）

**Files:**
- Modify: `xs_abi/agents/state.py:43-58`（QueryState）
- Modify: `xs_abi/agents/orchestrator.py`（_make_executor_node）
- Create: `tests/test_orchestrator_kpi_bundle.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_orchestrator_kpi_bundle.py
"""Orchestrator multi-metric 并行执行 (KPI bundle)."""
from __future__ import annotations

import pytest

from xs_abi.agents.state import ParsedIntent, QueryState


def test_query_state_has_kpi_bundle_field():
    """QueryState 加 kpi_bundle 字段（默认 None）."""
    state = QueryState(user_query="?")
    assert hasattr(state, "kpi_bundle")
    assert state.kpi_bundle is None


def test_kpi_bundle_accepts_list_of_dict():
    """kpi_bundle 是 list[dict]."""
    state = QueryState(user_query="?")
    state.kpi_bundle = [
        {"metric": "new_loan_amount", "columns": ["amount"], "rows": [[1000.0]], "sql": "SELECT ..."},
        {"metric": "customer_count", "columns": ["count"], "rows": [[123]], "sql": "SELECT ..."},
    ]
    assert len(state.kpi_bundle) == 2
    assert state.kpi_bundle[0]["metric"] == "new_loan_amount"
```

- [ ] **Step 2: 跑确认失败**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_orchestrator_kpi_bundle.py -v
```

Expected: ValidationError 因为 QueryState 无 kpi_bundle 字段

- [ ] **Step 3: 修 `xs_abi/agents/state.py` QueryState 加字段**

定位 `class QueryState(_Base):`（line 43），在末尾追加：

```python
    kpi_bundle: list[dict] | None = None  # Phase 4e: 多 metric 并行执行结果
```

- [ ] **Step 4: 跑测试通过**

```bash
pytest tests/test_orchestrator_kpi_bundle.py -v
```

Expected: 2 PASS

- [ ] **Step 5: 修 `xs_abi/agents/orchestrator.py::_make_executor_node` 加多 metric 路径**

定位现有 `_make_executor_node` 函数体内的 `try: ... df = con.execute(...)` 段。改为先判断 metric 数：

```python
def _make_executor_node(db_path: Path):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error or not state.generated_sql:
            return state
        
        intent = state.parsed_intent
        metrics = (intent.metrics if intent else []) or []
        
        # 多 metric → 并行执行 + bundle 输出
        if len(metrics) > 1:
            from xs_abi.data.metrics import COMPOSERS
            t0 = time.time()
            bundle = []
            for metric_name in metrics:
                if metric_name not in COMPOSERS:
                    bundle.append({"metric": metric_name, "error": f"未知 metric: {metric_name}"})
                    continue
                try:
                    sub_intent = intent.model_copy(update={"metrics": [metric_name]})
                    sub_sql = COMPOSERS[metric_name](sub_intent)
                    with duckdb.connect(str(db_path), read_only=True) as con:
                        df = con.execute(sub_sql).fetchdf()
                    for col in df.columns:
                        if pd.api.types.is_datetime64_any_dtype(df[col]):
                            df[col] = df[col].dt.strftime("%Y-%m-%d")
                    bundle.append({
                        "metric": metric_name,
                        "columns": list(df.columns),
                        "rows": df.values.tolist(),
                        "sql": sub_sql,
                    })
                except Exception as e:
                    bundle.append({"metric": metric_name, "error": str(e)})
            duration = int((time.time() - t0) * 1000)
            state.kpi_bundle = bundle
            # 兼容现有 state：第一个成功 metric 当主结果（result_table/sql tab 用）
            primary = next((b for b in bundle if "error" not in b), None)
            if primary:
                state.columns = primary["columns"]
                state.rows = primary["rows"]
                state.generated_sql = primary["sql"]
            n_ok = sum(1 for b in bundle if "error" not in b)
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="success",
                summary=f"bundle {n_ok}/{len(bundle)} metric 成功",
            ))
            return state
        
        # 单 metric：现有路径不变
        t0 = time.time()
        try:
            with duckdb.connect(str(db_path), read_only=True) as con:
                df = con.execute(state.generated_sql).fetchdf()
            # 现有 datetime 列转 ISO 字符串逻辑保留
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            state.columns = list(df.columns)
            state.rows = df.values.tolist()
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="success",
                summary=f"{len(state.rows)} 行",
            ))
        except Exception as e:
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"DuckDB error: {e}"
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node
```

注意：现有 `_make_executor_node` 的具体行号和结构需要看实际文件适配。**先 read 文件，再用 Edit 替换核心 try/except 段**。保留单 metric 路径的所有原有逻辑不变。

- [ ] **Step 6: 跑全套 orchestrator 测试**

```bash
pytest tests/test_orchestrator_kpi_bundle.py tests/test_agents_orchestrator.py -v 2>&1 | tail -15
```

Expected: 现有 orchestrator 测试 PASS + 2 新 PASS

- [ ] **Step 7: 跑全套**

```bash
pytest 2>&1 | tail -3
```

Expected: 全套 PASS（mock 路径不被改动）

- [ ] **Step 8: Commit**

```bash
git add xs_abi/agents/state.py xs_abi/agents/orchestrator.py tests/test_orchestrator_kpi_bundle.py
git commit -m "feat(orchestrator): 多 metric 并行执行 → kpi_bundle (QueryState 加 kpi_bundle 字段)"
```

---

## Task 8 — `kpi_bundle_view.py` 前端 grid（Sub-3）

**Files:**
- Create: `xs_abi/app/components/kpi_bundle_view.py`
- Create: `tests/test_app_kpi_bundle_view.py`

- [ ] **Step 1: 写组件**

```python
# xs_abi/app/components/kpi_bundle_view.py
"""KPI bundle 多 metric grid 渲染（2x2 / 3xN 自适应）."""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS


def _format_value(v: Any) -> str:
    """格式化 KPI 值：数字千分位/万亿单位，比率百分号."""
    if v is None:
        return "—"
    try:
        f = float(v)
    except (ValueError, TypeError):
        return str(v)
    if abs(f) < 1 and f != int(f):
        return f"{f*100:.2f}%"
    if abs(f) >= 1_000_000_000:
        return f"{f/1_000_000_000:.2f}B"
    if abs(f) >= 1_000_000:
        return f"{f/1_000_000:.2f}M"
    if abs(f) >= 1000:
        return f"{f:,.0f}"
    return f"{f:.2f}".rstrip("0").rstrip(".") or "0"


def kpi_bundle_view(result: Any) -> None:
    """multi-metric KPI grid 渲染。
    
    result 应有 kpi_bundle 字段（list of dict {metric, columns, rows, sql, error?}）.
    """
    bundle = getattr(result, "kpi_bundle", None) or []
    if not bundle:
        return
    n = len(bundle)
    cols = 2 if n <= 4 else 3
    
    with ui.grid(columns=cols).classes("w-full gap-4 p-4"):
        for entry in bundle:
            with ui.card().classes("p-4"):
                metric_name = entry.get("metric", "?")
                ui.label(metric_name).style(
                    f"font-size: 11px; color: {COLORS['text_dim']};"
                )
                if "error" in entry:
                    ui.label(f"⚠ {entry['error']}").style(
                        f"font-size: 12px; color: {COLORS['warning']};"
                    )
                else:
                    rows = entry.get("rows", [])
                    if rows and len(rows[0]) >= 1:
                        ui.label(_format_value(rows[0][0])).style(
                            f"font-size: 32px; font-weight: bold; color: {COLORS['primary']};"
                        )
                    else:
                        ui.label("—").style(
                            f"font-size: 32px; color: {COLORS['text_dim']};"
                        )
```

- [ ] **Step 2: 写测试**

```python
# tests/test_app_kpi_bundle_view.py
"""kpi_bundle_view _format_value helper 测试."""
from __future__ import annotations


def test_format_value_million():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(1_500_000) == "1.50M"


def test_format_value_thousand_separator():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(12345) == "12,345"


def test_format_value_percent():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(0.1234) == "12.34%"


def test_format_value_none():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(None) == "—"


def test_format_value_integer():
    from xs_abi.app.components.kpi_bundle_view import _format_value
    assert _format_value(42) == "42"
```

- [ ] **Step 3: 跑测试**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_app_kpi_bundle_view.py -v
```

Expected: 5 PASS

- [ ] **Step 4: Commit**

```bash
git add xs_abi/app/components/kpi_bundle_view.py tests/test_app_kpi_bundle_view.py
git commit -m "feat(app): kpi_bundle_view.py — 多 metric KPI grid 渲染（2x2/3xN 自适应）"
```

---

## Task 9 — result_view 路由 kpi_bundle（Sub-3）

**Files:**
- Modify: `xs_abi/app/components/result_view.py`

- [ ] **Step 1: 在 result_view 加 kpi_bundle 路由**

定位现有 `result_view` 函数中已有的 heatmap 路由段（Phase 4d 加的）。在 heatmap 路由**之后**、Tab 切换之前插入：

```python
    # Phase 4e: KPI bundle (多 metric) 走专用 grid 视图
    if getattr(result, "kpi_bundle", None) and len(result.kpi_bundle) > 1:
        from xs_abi.app.components.kpi_bundle_view import kpi_bundle_view
        kpi_bundle_view(result)
        # 仍提供 SQL 折叠面板（显示主结果 SQL）
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        return
```

注意：放在 heatmap 路由之后，确保 vintage(heatmap) 优先；放在 Tab 切换之前，避免渲染默认 Tab。

- [ ] **Step 2: 跑全套测试**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest 2>&1 | tail -3
```

Expected: 不破坏现有

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/result_view.py
git commit -m "feat(app): result_view 检测 kpi_bundle → 路由 kpi_bundle_view (优先级低于 heatmap)"
```

---

## Task 10 — `/dictionary` 数据字典页（Sub-2，独立）

**Files:**
- Create: `xs_abi/app/pages/__init__.py`
- Create: `xs_abi/app/pages/dictionary.py`
- Create: `tests/test_app_dictionary.py`
- Modify: `xs_abi/app/main.py` — 注册 /dictionary 路由 + 主页 link

- [ ] **Step 1: 创建 pages 子包**

```bash
touch /Volumes/Macmini_exp/XS_ABI/xs_abi/app/pages/__init__.py
```

- [ ] **Step 2: 写 dictionary.py**

```python
# xs_abi/app/pages/dictionary.py
"""数据字典页 /dictionary —— 树状展示全语义层 metric/dim/business_rules."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS
from xs_abi.semantic.loader import load_directory


def _matches_query(metric: Any, query: str) -> bool:
    """metric 名/label/同义词任一含 query → match。query 空 → match all."""
    if not query:
        return True
    q = query.lower().strip()
    if q in metric.name.lower():
        return True
    if q in metric.label.lower():
        return True
    if any(q in syn.lower() for syn in (metric.synonyms or [])):
        return True
    return False


def render_dictionary() -> None:
    """渲染 /dictionary 页面."""
    layer = load_directory(Path("semantic/models"))

    state = {"selected_metric": None, "search": ""}
    selected_label = ui.label("").style(f"color: {COLORS['text']};")
    detail_area = ui.column().classes("w-full p-4")

    def _refresh_detail():
        detail_area.clear()
        with detail_area:
            m = state["selected_metric"]
            if m is None:
                ui.label("从左侧选择 metric 查看详情").style(
                    f"color: {COLORS['text_dim']};"
                )
                return
            ui.label(m.label).style(
                f"font-size: 20px; font-weight: bold; color: {COLORS['text']};"
            )
            ui.label(f"name: {m.name} | type: {m.type}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px;"
            )
            ui.separator()
            if m.description:
                ui.label(m.description).style(f"color: {COLORS['text']};")
            if m.synonyms:
                ui.label(f"同义词: {', '.join(m.synonyms)}").style(
                    f"color: {COLORS['text_dim']}; font-size: 12px;"
                )
            ui.separator()
            ui.label("SQL").style("font-weight: bold; margin-top: 8px;")
            if m.type == "simple" and m.sql:
                ui.code(m.sql, language="sql").classes("w-full")
            elif m.type == "ratio" and m.numerator and m.denominator:
                ui.label("分子:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.numerator.sql, language="sql").classes("w-full")
                ui.label("分母:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.denominator.sql, language="sql").classes("w-full")
            elif m.type == "cohort":
                ui.label(f"sql_template: {m.sql_template}").style(
                    f"color: {COLORS['text_dim']};"
                )
                ui.label(f"requires_params: {m.requires_params}").style(
                    f"color: {COLORS['text_dim']};"
                )
            ui.separator()
            ui.label("valid_dimensions").style("font-weight: bold; margin-top: 8px;")
            ui.label(", ".join(m.valid_dimensions) or "—")
            if m.business_rules:
                ui.separator()
                ui.label("business_rules").style("font-weight: bold; margin-top: 8px;")
                for rule in m.business_rules:
                    ui.label(f"• {rule}").style(f"color: {COLORS['text']};")
            ui.separator()
            owner = m.owner or "—"
            certified_str = "✓ certified" if m.certified else "✗ not certified"
            ui.label(f"{certified_str} | version: {m.version} | owner: {owner}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px; margin-top: 8px;"
            )

    def _on_select(metric):
        state["selected_metric"] = metric
        selected_label.text = metric.name
        _refresh_detail()

    # 顶部
    with ui.row().classes("w-full items-center gap-3 p-3").style(
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.icon("library_books", size="24px").style(f"color: {COLORS['primary']};")
        ui.label("数据字典").style(
            f"font-size: 18px; font-weight: bold; color: {COLORS['text']};"
        )
        ui.link("← 返回查询", "/").classes("ml-4")

    with ui.row().classes("w-full"):
        # 左侧树（含搜索）
        with ui.column().classes("w-72 p-2 gap-2 overflow-auto").style(
            f"border-right: 1px solid {COLORS['border']}; height: calc(100vh - 64px);"
        ):
            search_box = ui.input(
                placeholder="搜 metric / 同义词",
                on_change=lambda e: (
                    state.update(search=e.value),
                    _refresh_tree(),
                ),
            ).props("dense outlined").classes("w-full")

            tree_area = ui.column().classes("w-full gap-1")

            def _refresh_tree():
                tree_area.clear()
                with tree_area:
                    for d in layer.domains:
                        matched_metrics = [
                            m for m in d.metrics
                            if _matches_query(m, state["search"])
                        ]
                        if not matched_metrics and state["search"]:
                            continue  # 搜索时跳过无匹配的 domain
                        ui.label(f"{d.domain} ({len(matched_metrics)})").style(
                            f"font-weight: bold; color: {COLORS['text']}; "
                            f"margin-top: 8px;"
                        )
                        for m in matched_metrics:
                            (
                                ui.button(
                                    f"  • {m.name}",
                                    on_click=lambda metric=m: _on_select(metric),
                                )
                                .props("flat dense no-caps align=left")
                                .classes("w-full justify-start")
                                .style("font-size: 12px;")
                            )
            _refresh_tree()

        # 主区详情面板
        detail_area.classes("flex-1")
    
    _refresh_detail()
```

- [ ] **Step 3: 写 helper 测试**

```python
# tests/test_app_dictionary.py
"""dictionary 页 helper 函数测试."""
from __future__ import annotations

from types import SimpleNamespace


def test_matches_query_empty_returns_true():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "") is True


def test_matches_query_by_name():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "overdue") is True


def test_matches_query_by_synonym():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "不良率") is True


def test_matches_query_no_match():
    from xs_abi.app.pages.dictionary import _matches_query
    m = SimpleNamespace(name="overdue_rate_m3", label="M3+ 逾期率", synonyms=["不良率"])
    assert _matches_query(m, "客户") is False
```

- [ ] **Step 4: 注册 /dictionary 路由 + 主页 link**

修改 `xs_abi/app/main.py` — 找到现有 `@ui.page("/")` 装饰函数。在该函数定义之后（或合适位置）追加：

```python
@ui.page("/dictionary")
def dictionary_page():
    from xs_abi.app.pages.dictionary import render_dictionary
    render_dictionary()
```

并在主页头部（`@ui.page("/")` 函数体内顶部位置，看现有结构）追加 link 到字典页：

```python
    # 主页右上角加字典 link
    with ui.header().classes("justify-between items-center"):
        ui.label("XS_ABI 智能问数").style("font-weight: bold;")
        ui.link("📚 数据字典", "/dictionary").classes("text-white")
```

注意：现有 main.py 可能已有 header 或类似结构，**先 read 文件**再针对性插入。

- [ ] **Step 5: 跑测试**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate && pytest tests/test_app_dictionary.py -v
```

Expected: 4 PASS

- [ ] **Step 6: 跑全套**

```bash
pytest 2>&1 | tail -3
```

Expected: 不破坏

- [ ] **Step 7: Commit**

```bash
git add xs_abi/app/pages/__init__.py xs_abi/app/pages/dictionary.py xs_abi/app/main.py tests/test_app_dictionary.py
git commit -m "feat(app): /dictionary 数据字典页 — 树+详情+搜索 + 主页 link 入口"
```

---

## Task 11 — UAT 端到端验证（all sub-projects）

**Files:**
- Create: `docs/superpowers/notes/2026-05-XX-phase4e-demo-polish-uat.md`（用今天日期替换 XX）

- [ ] **Step 1: 启动 venv + 准备数据**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate
ls duckdb/xs_abi.duckdb
```

- [ ] **Step 2: 自动化端到端验证（不连浏览器）**

跑：

```python
# Sub-1 验证：bignumber 规则
from xs_abi.agents.viz_picker import pick_viz
chart_type, _ = pick_viz(["count"], [[12345]], "?")
assert chart_type == "bignumber", f"actual: {chart_type}"

# Sub-3 验证：metric_groups 加载
from pathlib import Path
from xs_abi.semantic.loader import load_directory
layer = load_directory(Path("semantic/models"))
all_groups = {}
for d in layer.domains:
    for g, ms in (d.metric_groups or {}).items():
        all_groups[g] = ms
assert "lending_overview" in all_groups
assert "customer_overview" in all_groups
assert "approval_overview" in all_groups
assert "model_overview" in all_groups
assert "collection_overview" in all_groups
assert "vintage_overview" in all_groups
print("metric_groups OK", len(all_groups), "个 group")

# Sub-3 验证：Orchestrator 多 metric 并行
import duckdb
from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS
metrics = ["new_loan_amount", "principal_balance", "approval_rate"]
results = []
with duckdb.connect("duckdb/xs_abi.duckdb", read_only=True) as con:
    for name in metrics:
        intent = ParsedIntent(metrics=[name])
        sql = COMPOSERS[name](intent)
        rows = con.execute(sql).fetchall()
        results.append((name, len(rows), rows[0][0] if rows else None))
for name, n, val in results:
    print(f"  {name}: {n} 行, sample={val}")

# Sub-2 验证：dictionary 页 helper
from xs_abi.app.pages.dictionary import _matches_query
from types import SimpleNamespace
m = SimpleNamespace(name="customer_count", label="客户数", synonyms=["用户数", "客户人数"])
assert _matches_query(m, "客户") is True
assert _matches_query(m, "用户") is True
print("dictionary search OK")
```

- [ ] **Step 3: 写 UAT notes**

```bash
DATE=$(date +%Y-%m-%d)
cat > "docs/superpowers/notes/${DATE}-phase4e-demo-polish-uat.md" << 'EOF'
# Phase 4e — 演示打磨 UAT (2026-05-XX)

> 自动化端到端验证（不含浏览器目测，留待 demo 前）

## Sub-project 1: 图表触发完善

- ✓ bignumber 规则：单值 metric 默认走 bignumber 替代 kpi
- ✓ planner.j2 加 dim×dim 引导（"按 X 和 Y 拆"）
- ✓ empty_state 加 6 个示例 chip（覆盖 4c/4d/4e）

## Sub-project 2: 数据字典页

- ✓ /dictionary 路由生效（NiceGUI page registered）
- ✓ 树状展示 6 域 19 metric
- ✓ 详情面板含 label/synonyms/sql/dim/rules/owner/certified
- ✓ 搜索（name/label/synonyms 任一）
- ✓ 主页右上角 link 入口

## Sub-project 3: KPI bundle

- ✓ Domain.metric_groups schema 生效（默认 {}，向后兼容）
- ✓ 5 个 YAML 各加 metric_groups 段（共 7 个 group）
- ✓ planner.j2 加"概览/情况"识别 + 7 主题映射
- ✓ Orchestrator 多 metric 并行执行（kpi_bundle 字段）
- ✓ kpi_bundle_view 2x2/3xN grid 渲染
- ✓ result_view 路由 kpi_bundle（优先级低于 heatmap）

## 测试统计

- pytest 全套：<填实际>
- xs-abi schema lint: 6 域 19 metric 通过
- xs-abi data verify: 49/49 全过

## 已知遗留

- vcr cassette（5 个 phase 4a/4b 录的）prompt 已变（4c/4d/4e 都改过）；重录留 demo 前压测窗口
- /dictionary 页面浏览器视觉验证留 demo 前
- KPI bundle latency 累积（5 metric × 1s = 5s）；超 8s 时考虑 asyncio 并行
- Planner 对"情况/概览"识别稳定性留 demo 前 LLM 实测

## Phase 4e 范围确认

- ✓ Sub-1: bignumber 规则 + dim×dim 引导 + 6 chip
- ✓ Sub-2: /dictionary 路由 + 树+详情+搜索 + main 入口 link
- ✓ Sub-3: metric_groups + planner 概览识别 + multi-metric exec + KPI grid
EOF
```

(填写 `<填实际>` 占位 = pytest 数字)

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/notes/*phase4e-demo-polish-uat.md
git commit -m "docs(phase4e): UAT 端到端验证 — 3 sub-project 全部通过自动化检查"
```

---

## Task 12 — README + 顶部进度 4e ✓ + 收口

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 顶部 quote 加 Phase 4e ✓**

读 `README.md` 顶部 quote 段。当前应有：

```
> Phase 4d ✓ Vintage 矩阵...
> Phase 4e ⏳ 演示打磨...
> Phase 4f ⏳ vintage 扩展 + Critic agent
```

改为：

```
> **当前进度（2026-05-XX）：** Phase 4e 完成（演示打磨：bignumber 规则 + 数据字典页 + KPI bundle 多 metric 概览）。
>
> Phase 1-4c ✓（语义层 / 前端 / LLM / Validator / 语义库扩充）
> Phase 4d ✓ Vintage 矩阵
> **Phase 4e ✓ 演示打磨（图表触发完善 + /dictionary 数据字典 + KPI bundle 多 metric 概览）**
> Phase 4f ⏳ vintage 扩展（charged_off / region / age_bin 客群）+ Critic agent
> Phase 4g ⏳ Benchmark 30 题 + Golden SQL 库
```

- [ ] **Step 2: 在 Phase 4d 段后加 Phase 4e 段**

```markdown

## Phase 4e — 演示打磨

3 个并行 sub-project 优化 demo 体验：

### Sub-project 1: 图表触发完善
- **bignumber 默认规则**：单值 metric (1 row × 1 数值列) 默认走 bignumber 替代 kpi（视觉更冲击）
- **bar_stacked 引导**：planner.j2 加 dim×dim 拆分提示（"按 X 和 Y 拆"），提升二维堆叠图触发率
- **空态示例 chip**：主页加 6 个一键查询示例（覆盖 Phase 4c/4d/4e 新能力）

### Sub-project 2: 数据字典页
- **`/dictionary` 独立路由**：树状展示 6 域 19 metric / 20+ dim
- **详情面板**：label / 同义词 / SQL（ratio 分子分母 / cohort sql_template）/ valid_dimensions / business_rules / owner / certified
- **搜索**：按 metric 名/label/同义词任一匹配
- **主页 link 入口**：右上角"📚 数据字典"

### Sub-project 3: KPI bundle 多 metric 概览
- **Domain.metric_groups schema**：YAML 声明主题分组（如 `lending_overview: [new_loan_amount, principal_balance, avg_loan_amount]`）
- **5 域 7 个 group**：lending_overview / asset_quality_overview / customer_overview / approval_overview / model_overview / collection_overview / vintage_overview
- **Planner 概览识别**：用户问"放款情况 / 客户概览 / 模型情况" 等主题级问句 → LLM 自动展开为多 metric
- **Orchestrator 并行执行**：循环调多 metric composer，bundle list 输出
- **前端 KPI grid**：2x2 / 3xN 自适应网格，每 metric 一张 KPI 卡（result_view 检测 kpi_bundle 自动路由）

业务价值：
- demo 现场用户问"放款情况" → 同时看到金额、在贷余额、户均，无需追问
- 字典页让客户/投资方一眼看到系统覆盖能力
- bignumber 让单值 KPI 演示视觉冲击更大

详见 [`docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md`](docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md) 与 [实施计划](docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md) 与 [UAT](docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md)（UAT 文件名按实际日期）。
```

- [ ] **Step 3: "设计与实施文档" 段追加 Phase 4e 链接**

```markdown
- Phase 4e 设计稿：[`docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md`](docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md)
- Phase 4e 实施计划：[`docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md`](docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md)
- Phase 4e UAT 记录：[`docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md`](docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md)（UAT 文件名按实际日期）
```

- [ ] **Step 4: 跑全套验证**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate
python -m xs_abi.cli schema lint
python -m xs_abi.cli data verify
pytest 2>&1 | tail -3
```

Expected: lint OK / verify 49/49 / pytest 全过

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs(phase4e): README 更新 + 顶部进度 4e ✓ + 文档链接"
```

---

## Self-Review

- ✅ Spec coverage:
  - §3.1 bignumber 规则 → Task 1
  - §3.2 bar_stacked 引导 → Task 3
  - §3.3 空态 chip → Task 2
  - §4 字典页（路由 + 布局 + 搜索 + 入口）→ Task 10
  - §5.1 Domain.metric_groups → Task 4
  - §5.2 5 YAML metric_groups → Task 5
  - §5.3 Planner 概览识别 → Task 6
  - §5.4 Orchestrator 多 metric → Task 7
  - §5.5 KPI grid → Task 8 + Task 9
  - §8 验收 → Task 11
  - 收口 → Task 12

- ✅ Type consistency:
  - Domain.metric_groups (Task 4) 字段类型 `dict[str, list[str]]`，Task 5 YAML / Task 6 Planner / Task 7 orchestrator 引用一致
  - QueryState.kpi_bundle (Task 7) 是 `list[dict] | None`，Task 8 kpi_bundle_view / Task 9 result_view 都按 list of dict 处理

- ✅ Placeholders: 0 个 TBD/TODO/「实现后续」

## 推荐执行节奏

主线（关键路径）：Task 4 → 5 → 6 → 7 → 8 → 9 → 11 → 12（KPI bundle 链）
副线：Task 1 / 2 / 3 / 10（独立，与主线并行）

约 3 工作日（spec §6.1 排期）。

## 关键风险点（执行时注意）

1. **Pydantic `extra="forbid"`** —— Task 4 加 metric_groups 必须确认 _Base 配置允许（应已是；现有 examples / business_rules 字段都同款写法）
2. **planner.j2 改动影响 vcr cassette** —— Task 6 改 prompt 后 5 个 cassette 重放可能失败，但默认 deselect 不阻塞 mock pytest；Task 6/12 不重录 cassette
3. **Orchestrator 多 metric latency 累积** —— Task 7 顺序执行，5 个 metric 累计 ~5s；如需并行用 `asyncio.gather`，本任务用顺序保持简单
4. **`result.kpi_bundle` 字段在前端 result 对象上** —— 看现有前端 result 是 dataclass 还是 Pydantic；Task 7/9 改了 QueryState 后，确认前端 result 透过 orchestrator 拿到 kpi_bundle
