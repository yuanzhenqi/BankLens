# Phase 4e — 演示打磨设计

**日期**：2026-05-01
**作者**：Claude（与用户协作 brainstorm）
**关联文档**：
- 母 spec：`docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md`
- 上一阶段：`docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`

## 0. 背景与目标

### 0.1 背景

Phase 4d 完成后系统已经能问 19 个 metric / 9 chart 类型 / vintage 矩阵分析。还有 3 个 demo 体验上的小坑没填：

1. **图表触发不完善**：bignumber 类型加进来了但没规则触发；bar_stacked 用户问出来频率低；空态没有示例引导
2. **指标透明度不足**：用户/客户看 demo 时不知道"系统懂哪些指标"，缺一个数据字典页
3. **单 metric 缺乏概览**：问"放款情况"只会出一个 metric，业务上希望同时看 {放款金额、放款人数、通过率} 等"基础字段"

### 0.2 目标

3 个并行 sub-project 一波打磨：

- **Sub-project 1: 图表触发完善** —— bignumber 默认规则 / bar_stacked 优化 / 空态示例 chip
- **Sub-project 2: 数据字典页** —— `/dictionary` 路由展示全 metric/dim/business_rules
- **Sub-project 3: KPI bundle** —— Planner 多 metric 输出 + 基础字段"联想"（YAML metric_groups 驱动）

### 0.3 验收门槛

- 浏览器问"放款情况" → 同时显示 ≥3 个 KPI 卡（金额/人数/通过率），不再是单卡
- 浏览器打开 `/dictionary` → 看到 6 域 19 metric / 20+ dim 完整列表 + 详情面板 + 搜索
- 浏览器问"客户总数"（单值 metric）→ 默认 bignumber 大字号显示
- 主页空态点示例 chip → 自动填入查询输入并跑

## 1. 范围与不在范围内的工作

### 1.1 在范围内（3 sub-project）

- (1) bignumber 触发规则（覆盖单值 metric 默认）
- (1) bar_stacked 触发条件复盘（提升触发率）
- (1) 主页空态 4-6 个示例 chip
- (2) `/dictionary` 路由 + 树状结构 + 详情面板 + 搜索
- (3) Planner prompt 加"概览"识别（"情况/概况/概览"关键词）
- (3) 5 域各加 `metric_groups:` 段（如 `lending_overview`、`customer_overview` 等）
- (3) Orchestrator 多 metric 并行执行
- (3) result_view 多 KPI grid 渲染

### 1.2 明确不在范围内

- ❌ Critic agent / 智能 enrichment（推 4f）
- ❌ vintage 扩展（charged_off / region 客群，推 4f）
- ❌ Benchmark 30 题 / Golden SQL 库（推 4g）
- ❌ 字典页可编辑（PoC 只读）
- ❌ KPI bundle 多于 5 个 metric（演示 grid 限制）
- ❌ bundle 视图含 chart（仅 KPI 卡，要 chart 还是问具体 metric）

## 2. 架构总览

### 2.1 文件 + 模块布局

```
xs_abi/
├── app/
│   ├── pages/
│   │   └── dictionary.py            # 【新】/dictionary 路由 + tree + detail + search
│   ├── components/
│   │   ├── empty_state.py           # 【扩】加 4-6 个示例 chip
│   │   ├── result_view.py           # 【扩】检测 result.kpi_bundle → 多 KPI grid 渲染
│   │   └── kpi_bundle_view.py       # 【新】KPI bundle grid 组件
│   └── main.py                      # 【扩】注册 /dictionary 路由
│
├── agents/
│   ├── viz_picker.py                # 【扩】+ _rule_bignumber（rows=1, cols=1 → bignumber）
│   ├── orchestrator.py              # 【扩】检测 multi-metric intent → 并行执行 + bundle 输出
│   ├── planner.py                   # 【扩】返多 metric (Pydantic schema 已支持)
│   └── prompts/planner.j2           # 【扩】+ "概览/情况" 识别规则 + metric_groups 引用
│
├── semantic/
│   ├── models.py                    # 【扩】Domain 加 metric_groups: dict[str, list[str]]
│   └── loader.py                    # 自动加载 metric_groups（无需改）
│
├── data/metrics/
│   └── (无变化)
│
semantic/models/
├── asset_quality.yml                # 【扩】+ metric_groups 段（lending_overview, asset_overview）
├── customer.yml                     # 【扩】+ metric_groups (customer_overview)
├── credit_application.yml           # 【扩】+ metric_groups (approval_overview, model_overview)
└── collection.yml                   # 【扩】+ metric_groups (collection_overview)
```

### 2.2 关键架构决定

1. **`/dictionary` 独立路由**而非 Tab：字典内容多（19 metric × 各 ~10 字段 + 20+ dim），单独页面有空间。
2. **`metric_groups` 在 YAML domain 顶层**：每域可声明多个 group（不限于 "overview"），格式 `metric_groups: {<group_name>: [<metric_name>, ...]}`。
3. **Planner 输出多 metric** —— 现有 `ParsedIntent.metrics: list[str]` 已支持；orchestrator 当前只用 [0]，扩成 for 循环并行执行。
4. **bundle 状态在 QueryState**：新加 `kpi_bundle: list[BundleEntry]` 或类似；result_view 检测到非空时走 grid 视图。
5. **bignumber 规则**：1 row × 1 数值列 → 默认 bignumber 替代 kpi。`viz_picker` 规则链最末加（不影响现有 line/bar/pie 等优先级）。

## 3. Sub-project 1: 图表触发完善

### 3.1 bignumber 默认规则

`xs_abi/agents/viz_picker.py` 加：

```python
def _rule_bignumber(columns, rows) -> tuple[str, dict] | None:
    """单值 metric (1 row, 1 数值列) → bignumber（视觉更冲击的 KPI）."""
    if len(rows) == 1 and len(columns) == 1 and rows[0] and rows[0][0] is not None:
        from xs_abi.app.components.result_chart import build_echart_option
        return ("bignumber", build_echart_option(columns, rows, "bignumber"))
    return None
```

插入位置：`_try_rules` 现有规则链末尾，**在 fallback `kpi`/`table` 之前**。优先级 heatmap > funnel > pie > multi-line > bar_stacked > **bignumber** > 现有 fallback。

`bignumber` chart_type 在 Phase 4c 已经存在 `_bignumber_option`；只是没有规则触发，仅 LLM 兜底偶尔选。本任务给它默认规则。

### 3.2 bar_stacked 触发完善

Phase 4c 已加 `_rule_bar_stacked`（3 列 + 非时间首列 + ≤30 行）。Phase 4e 不改规则，但**Planner prompt 加引导**：

`planner.j2` 在 dimensions 说明段加：

```
- 用户问"按 X 和 Y 拆分" → 返 dimensions=[X, Y]（双 dim 触发 bar_stacked）
- 用户问"X × Y 矩阵" / "X × Y 交叉" → 双 dim
```

让 LLM 主动产 dim×dim 输出。

### 3.3 主页空态示例 chip

`xs_abi/app/components/empty_state.py` —— 在现有空态（来自 Phase 2）的"推荐 chip"区域加 4-6 个新示例（覆盖 Phase 4c/4d 新能力）：

```python
EXAMPLE_CHIPS = [
    "今年三月份消费贷的不良率",          # A path KPI
    "客户数按年龄段",                    # 派生 dim → pie
    "催收案件按 stage",                  # funnel
    "消费贷 vintage 表现",               # heatmap (4d)
    "近 6 个月放款趋势按产品类型",       # bar_stacked
    "放款情况",                          # KPI bundle (4e Sub-3)
]
```

点击 chip → 自动填入 input + 触发查询。

## 4. Sub-project 2: 数据字典页 `/dictionary`

### 4.1 布局

```
┌─ 顶栏 ─────────────────────────────────────────────────────────┐
│ 数据字典  [搜索: ___________ ]      [跳转: 资产质量▾]            │
└─────────────────────────────────────────────────────────────────┘

┌─ 左侧侧边栏 ─────┐  ┌─ 主区（详情面板）──────────────────────┐
│ 资产质量 (6)     │  │ 选中: overdue_rate_m3                  │
│  • overdue_m3    │  │ ─────────────────────────────────────  │
│  • overdue_m1    │  │ 标签: M3+ 逾期率                        │
│  • new_loan_amt  │  │ 类型: ratio                             │
│  • principal_bal │  │ 同义词: M3+, 90+逾期率, 不良率            │
│  • approval_rate │  │ ─────────────────────────────────────  │
│  • avg_loan_amt  │  │ SQL：                                   │
│ 客户 (2)         │  │   分子: SUM(CASE overdue_days≥90 ...)   │
│  • cust_count    │  │   分母: SUM(principal_balance)          │
│  • new_cust_cnt  │  │ ─────────────────────────────────────  │
│ 产品 (0)         │  │ valid_dimensions:                       │
│ 风控 (6)         │  │   product_type, channel, region,        │
│  • reject_rate   │  │   stat_date, loan_status                │
│  • apply_count   │  │ ─────────────────────────────────────  │
│  • model_ks      │  │ business_rules:                         │
│  • model_psi     │  │   - 分母剔除已核销（CHARGED_OFF）        │
│  • model_auc     │  │   - M3+ 按快照日当日计算...              │
│  • strategy_hr   │  │ ─────────────────────────────────────  │
│ 催收 (2)         │  │ ✓ certified | version: 1.0              │
│ Vintage (3)      │  │ owner: risk_modeling@bank.com           │
└──────────────────┘  └─────────────────────────────────────────┘
```

切换 tab："Metrics（默认） / Dimensions / Business Rules / Joins"

### 4.2 实现

`xs_abi/app/pages/dictionary.py`：

```python
from nicegui import ui
from pathlib import Path

from xs_abi.semantic.loader import load_directory


@ui.page("/dictionary")
def dictionary_page():
    layer = load_directory(Path("semantic/models"))
    # ... 树渲染 + 选中态 + 详情 panel + 搜索 filter
    # selected_metric = {"value": layer.domains[0].metrics[0].name}
    # 树 click → 更新 selected → refresh detail
```

具体组件：
- `ui.left_drawer()` 树（NiceGUI 自带）
- `ui.input(...).bind_value()` 搜索（client-side filter）
- `ui.column()` 详情卡（card 样式）
- 4 个 tab 切换（metrics / dimensions / rules / joins）

### 4.3 入口 link

`xs_abi/app/main.py` 在主页右上角加：

```python
ui.link("📚 指标字典", "/dictionary").classes("ml-auto")
```

### 4.4 搜索

按 metric.name / metric.label / metric.synonyms 任一含 query string → 高亮 + 自动展开域。

## 5. Sub-project 3: KPI bundle

### 5.1 metric_groups schema 扩展

`xs_abi/semantic/models.py::Domain` 加：

```python
class Domain(_Base):
    # ... existing fields
    metric_groups: dict[str, list[str]] = PydField(default_factory=dict)
```

值是 `{group_name: [metric_name, ...]}`。

### 5.2 各域定义 group

```yaml
# semantic/models/asset_quality.yml 末尾
metric_groups:
  lending_overview: [new_loan_amount, principal_balance, avg_loan_amount]
  asset_quality_overview: [overdue_rate_m3, overdue_rate_m1, principal_balance]
  vintage_overview: [vintage_d30plus_rate, vintage_d7plus_rate, vintage_d1plus_rate]   # 实际放 vintage.yml

# semantic/models/customer.yml
metric_groups:
  customer_overview: [customer_count, new_customer_count]

# semantic/models/credit_application.yml
metric_groups:
  approval_overview: [apply_count, approval_rate, reject_rate]
  model_overview: [model_ks, model_psi, model_auc]

# semantic/models/collection.yml
metric_groups:
  collection_overview: [collection_case_count, collection_recovery_rate]

# semantic/models/vintage.yml
metric_groups:
  vintage_overview: [vintage_d30plus_rate, vintage_d7plus_rate, vintage_d1plus_rate]
```

### 5.3 Planner prompt 扩展

`xs_abi/agents/prompts/planner.j2` 加：

```
当用户问"X 情况 / 概况 / 概览 / 看一下 X" 这类**主题级**问句时：
- 识别主题（放款 / 客户 / 审批 / 模型 / 催收 / vintage）
- 返 metrics 列表（多个），由 metric_groups 提供候选

可识别主题映射示例：
- "放款情况/概览" → metrics=[new_loan_amount, principal_balance, avg_loan_amount]
- "客户情况/概览" → metrics=[customer_count, new_customer_count]
- "审批情况/概览" → metrics=[apply_count, approval_rate, reject_rate]
- "模型情况/概览" → metrics=[model_ks, model_psi, model_auc]
- "催收情况/概览" → metrics=[collection_case_count, collection_recovery_rate]

注意：单 metric 问句保持原行为（不强制扩展），仅"情况/概览"明确触发。
```

LLM 看到 prompt 自动按映射出 list；后续 orchestrator 收到多 metric 走 bundle 路径。

### 5.4 Orchestrator 多 metric 并行执行

`xs_abi/agents/orchestrator.py::_make_executor_node` 现有逻辑跑单 SQL。扩展：

```python
async def node(state):
    if state.execution_error or not state.parsed_intent:
        return state
    
    metrics = state.parsed_intent.metrics or []
    if len(metrics) <= 1:
        # 现有路径：单 metric → 单 SQL
        ...
        return state
    
    # 新路径：多 metric bundle
    bundle: list[dict] = []  # 每个 metric 一条结果
    for metric_name in metrics:
        try:
            sql = COMPOSERS[metric_name](state.parsed_intent.model_copy(
                update={"metrics": [metric_name]}
            ))
            with duckdb.connect(str(db_path), read_only=True) as con:
                df = con.execute(sql).fetchdf()
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            bundle.append({
                "metric": metric_name,
                "columns": list(df.columns),
                "rows": df.values.tolist(),
                "sql": sql,
            })
        except Exception as e:
            bundle.append({"metric": metric_name, "error": str(e)})
    
    state.kpi_bundle = bundle
    # 兼容现有 state：把第一个成功的 metric 当主结果
    primary = next((b for b in bundle if "error" not in b), None)
    if primary:
        state.columns = primary["columns"]
        state.rows = primary["rows"]
        state.generated_sql = primary["sql"]
    return state
```

`QueryState` 加 `kpi_bundle: list[dict] | None = None`。

### 5.5 KPI bundle grid 渲染

`xs_abi/app/components/kpi_bundle_view.py`：

```python
def kpi_bundle_view(result):
    """multi-metric KPI grid（2x2 或 3xN 自适应）."""
    bundle = result.kpi_bundle
    if not bundle:
        return
    n = len(bundle)
    cols = 2 if n <= 4 else 3
    with ui.grid(columns=cols).classes("w-full gap-4"):
        for entry in bundle:
            with ui.card().classes("p-4"):
                ui.label(entry["metric"]).classes("text-sm text-gray-500")
                if "error" in entry:
                    ui.label(f"⚠ {entry['error']}").classes("text-red-600")
                else:
                    rows = entry["rows"]
                    if rows and len(rows[0]) >= 1:
                        ui.label(_format_value(rows[0][0])).classes(
                            "text-3xl font-bold text-blue-600"
                        )
```

`result_view.py` 检测：

```python
if result.kpi_bundle and len(result.kpi_bundle) > 1:
    from xs_abi.app.components.kpi_bundle_view import kpi_bundle_view
    kpi_bundle_view(result)
    return
# ... 现有逻辑
```

## 6. 实施任务拆分

12 个 milestone，~3 工作日：

| # | Milestone | 工时 | 依赖 | 子项目 |
|---|---|---|---|---|
| **M1** | viz_picker `_rule_bignumber` 加规则 + 单测 | 0.3d | 无 | 1 |
| **M2** | empty_state 加 6 个示例 chip + chip 触发查询逻辑 | 0.3d | 无 | 1 |
| **M3** | planner.j2 加 dim×dim 引导（bar_stacked 提示） | 0.1d | 无 | 1 |
| **M4** | semantic/models.py Domain 加 metric_groups + 单测 | 0.3d | 无 | 3 |
| **M5** | 5 个 YAML 加 metric_groups 段 + lint pass | 0.3d | M4 | 3 |
| **M6** | planner.j2 加"概览/情况"识别 + group 引用 | 0.2d | M5 | 3 |
| **M7** | QueryState + orchestrator 加多 metric 并行执行（kpi_bundle） | 0.5d | M6 | 3 |
| **M8** | kpi_bundle_view.py 前端 grid 组件 + 单测 | 0.3d | M7 | 3 |
| **M9** | result_view 路由 kpi_bundle | 0.2d | M8 | 3 |
| **M10** | dictionary.py /dictionary 页面（树 + 详情 + 搜索）| 1.0d | 无（独立）| 2 |
| **M11** | UAT 端到端验证 + 文档 | 0.5d | M1-M10 | all |
| **M12** | README + 顶部 quote 4e ✓ + 收口 | 0.2d | M11 | all |

主线（关键路径）：M1 → M4 → M5 → M6 → M7 → M8 → M9 → M11 → M12 = ~3d
副线 1：M2 / M3（与 M1 同期）
副线 2：M10（完全独立，与 M1-M9 并行）

### 6.1 推荐排期（3 天）

| 工作日 | 主线 | 副线 |
|---|---|---|
| **D1** | M1 + M4 + M5 | M2 + M3 / M10 启动 |
| **D2** | M6 + M7 + M8 | M10 完成 |
| **D3** | M9 + M11 + M12 | — |

## 7. 风险点

| # | 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|---|
| 1 | Planner LLM 对"情况/概览"识别不稳定（有时返单 metric） | 中 | bundle 不触发 | UAT 多测几个变体；prompt 用 few-shot 加强 |
| 2 | 多 metric 并行执行 latency 累积（5 个 metric × 1s = 5s） | 中 | demo 等待感差 | UAT 时记录；如果超 8s 考虑 asyncio 并行 |
| 3 | metric_groups 引用失效 metric 名 | 低 | lint 失败 | schema lint 加 GROUP001 校验 |
| 4 | bignumber 默认替代 kpi 后影响视觉一致性 | 中 | demo 演示风格突变 | bignumber 与 kpi 风格保持一致（同色，仅字号） |
| 5 | /dictionary 渲染 19 metric × ~10 字段 卡顿 | 低 | 字典页加载慢 | client-side virtualization 不需要（量小）|
| 6 | result_view 多个分支（heatmap, kpi_bundle, normal）逻辑膨胀 | 低 | 路由顺序混乱 | 明确优先级：heatmap > kpi_bundle > normal Tab |

## 8. 验收清单

- [ ] `xs-abi schema lint` 通过 → "OK 6 域 19 metric"（不变）+ metric_groups 校验
- [ ] `pytest -v` 全过（现有 349 + Phase 4e 新增 ~15 测试）
- [ ] 浏览器问"放款情况" → 看到 ≥ 3 个 KPI 卡（金额/在贷/户均）
- [ ] 浏览器问"客户情况" → 看到 customer_count + new_customer_count
- [ ] 浏览器问"客户总数" → bignumber 大字号
- [ ] 浏览器主页空态 → 6 个示例 chip 可点击
- [ ] 浏览器 `/dictionary` → 19 metric 全列出，详情面板 + 搜索可用
- [ ] README 顶部 quote 加 "Phase 4e ✓ 演示打磨"
- [ ] commit 链清晰（per-component / per-milestone）

## 9. 不在 Phase 4e 范围（明确排除）

- ❌ Critic agent / 智能 enrichment（推 4f）
- ❌ vintage 扩展（charged_off / region 客群）（推 4f）
- ❌ Benchmark 30 题 + Golden SQL 库（推 4g）
- ❌ 字典页可编辑 / 增删 metric
- ❌ KPI bundle 多于 5 个 metric / bundle 含图表（仅 KPI 卡）
- ❌ Planner 自动跨域扩展（如"放款情况"自动加催回率）

## 附录 A: Brainstorm 决策追溯

| Q | 决策 |
|---|---|
| Q1 KPI bundle 触发机制 | A: YAML metric_groups 声明 + Planner 识别"情况/概览"关键词 |
| Q2 数据字典页路由 | A: 独立路由 `/dictionary` + 主页右上角 link |
| Q3 bignumber 触发规则 | A: 1 row × 1 数值列 默认 bignumber 替代 kpi |

## 附录 B: Phase 4 路线图（更新）

- Phase 4a ✓ A 路径扩展
- Phase 4b ✓ Validator + Refiner
- Phase 4c ✓ 语义库扩充
- Phase 4d ✓ Vintage 矩阵
- **Phase 4e ⏳ 演示打磨（本文档）**
- Phase 4f ⏳ vintage 扩展（charged_off / region / age_bin）+ Critic agent
- Phase 4g ⏳ Benchmark 30 题 + Golden SQL 库
