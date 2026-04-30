# Phase 4d — Vintage 矩阵分析设计

**日期**：2026-04-30
**作者**：Claude（与用户协作 brainstorm）
**关联文档**：
- 母 spec：`docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md`
- 上一阶段：`docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`

## 0. 背景与目标

### 0.1 业务问题

Vintage 分析是消金风控的看家招牌指标 —— 把贷款按放款月份（cohort）分组，跟踪每个 cohort 的逾期率随月份积累（MOB, Months on Book）的变化。形成"上三角"形态的矩阵：

```
            MOB1   MOB2   MOB3   MOB4   ...   MOB12
2024-01    0.1%   0.5%   1.2%   2.0%    ...   3.5%    ← 老 cohort 完整
2024-02    0.1%   0.4%   1.1%   1.9%    ...   3.4%
...                                              ...
2025-09    0.1%   0.4%   ...                          ← 新 cohort 缺右上
2025-10    0.1%   ...
```

业务用 vintage 矩阵看：
- **同 cohort 不同 MOB**：每个 cohort 的逾期累计速度
- **不同 cohort 同 MOB**：客群质量漂移（同一 MOB 月，新 cohort 比老 cohort 高 → 风险恶化）
- **不同客群（segmented vintage）**：高/低收入、产品类型、渠道之间的 vintage 形态差异

### 0.2 现状缺口

Phase 4c 完成后系统已有 18 个 metric / 5 域 / 8 chart 类型，但**没有 vintage**：
- ❌ 无 vintage metric（没有"按 cohort × MOB cumulative ever delinquent"语义的 SQL builder）
- ❌ 无 heatmap 图表类型（vintage 矩阵的视觉本体）
- ❌ 无客群切片 UI（用户切换客群维度查看不同 vintage 的能力）

### 0.3 目标

- 新增 3 个 metric：`vintage_d1plus_rate` / `vintage_d7plus_rate` / `vintage_d30plus_rate`
- 新增 1 个图表类型：`heatmap`（cohort × MOB → 颜色梯度坏率）
- 支持**客群拆分**：4 个维度（`channel` / `product_type` / `income_level` / `credit_score_bin`）
- 矩阵左侧增加**放款金额参考列**（cohort 体量标识）
- 前端：切片器（默认）+ small multiples（按需开启）+ heatmap/table 视图 toggle

### 0.4 验收门槛

- 浏览器问"消费贷的 vintage 表现" → 看到 cohort × MOB 矩阵 + 左侧放款金额列
- 切换"按 income_level 拆" → 切片器出现 (low/mid/high) → 切换显示对应矩阵
- 点 small multiples toggle → 同时并排 4 个矩阵
- 点 heatmap/table toggle → 视图切换
- `xs-abi schema lint` 通过 / `xs-abi data verify` 通过 / pytest 全过

## 1. 范围与不在范围内的工作

### 1.1 在范围内

- L1：3 个 vintage metric YAML 声明（在新文件 `semantic/models/vintage.yml` 或扩 `asset_quality.yml`）
- L2：3 个 vintage A 路径 composer（共享 builder + K 阈值参数）
- L3：vintage 专用 manifest entries 验证（每 metric 选 2-3 个 cohort × MOB cell 锁定值）
- L4：`heatmap` 图表类型 + viz_picker 规则
- L5：前端 vintage 视图组件（切片器 + small multiples toggle + heatmap/table toggle + 放款金额参考列）
- L6：Planner prompt 教 LLM 识别"vintage / 三角图 / cohort 表现"等关键词

### 1.2 明确不在范围内

- ❌ vintage metric 之外的 cohort 分析（如 vintage_charged_off_rate / vintage_recovery_rate / vintage_psi）
- ❌ region / age_bin 客群拆（推到 4f）
- ❌ MOB 步长可调 / cohort 粒度可切（PoC 固定每月）
- ❌ Vintage 预测模型（基于 hazard 拟合）
- ❌ vintage 时间窗自动调整（PoC 固定 MOB 1-24）
- ❌ 多 metric 一次出（"放款情况" 概览） — 推 Phase 4e

## 2. 架构总览

### 2.1 文件 + 模块布局

```
semantic/models/
└── vintage.yml                     # 【新】vintage 专题域 — 3 metric + heatmap 维度白名单

xs_abi/data/metrics/
├── _values.py                      # 【扩】加 VINTAGE_FILTER_VALUES（含 4 客群维度合法值）
├── _vintage_builder.py             # 【新】vintage 专用 SQL builder (cumulative ever delinquent)
├── vintage_d1plus_rate.py          # 【新】K=1
├── vintage_d7plus_rate.py          # 【新】K=7
├── vintage_d30plus_rate.py         # 【新】K=30
└── __init__.py                     # 【扩】注册 3 个新 composer

xs_abi/agents/
├── viz_picker.py                   # 【扩】+ _rule_heatmap (vintage 形态识别)
└── prompts/
    ├── planner.j2                  # 【扩】+ vintage / cohort / 三角图 关键词
    └── viz_picker.j2               # 【扩】候选枚举 8 → 9（加 heatmap）

xs_abi/app/components/
├── result_chart.py                 # 【扩】+ _heatmap_option (ECharts heatmap)
├── vintage_view.py                 # 【新】Vintage 专用 view（切片器 + small multiples + 视图 toggle）
└── result_view.py                  # 【扩】检测 chart_type=heatmap 时路由到 vintage_view

xs_abi/data/manifest.py             # 【扩】加 vintage 3 metric 的 generator block

semantic/golden_sql/                # （4e 才用，本阶段不动）
```

### 2.2 关键架构决定

1. **vintage 单独成域** vs 合到 `asset_quality.yml`：选**单独 `vintage.yml`** 域 — vintage 是专题分析，与单值 metric 在 schema/composer/UI 层都不同（sql_template 模式 vs simple agg），分文件清晰。
2. **3 个 metric 共享 `_vintage_builder.py`**：避免每个 K 阈值重复 100+ LOC SQL；builder 接受 `dpd_threshold: int` 参数（1/7/30）。
3. **客群拆走 GROUP BY 而非 filter**：单次 SQL 出全部客群切片（cohort × MOB × 4 segments），前端按选中客群 filter 渲染。代价：行数翻 4 倍，但 PoC 数据量小（<10K 行）可接受；优势：切片器切换无需重新查询。
4. **`heatmap` 是新独立 chart 类型**，不沿用 bar_stacked。原因：vintage 矩阵是二维数值热力，渲染逻辑（颜色梯度、上三角空缺）和 stacked bar 完全不同。
5. **放款金额参考列**：与 vintage rate 矩阵同 SQL 输出 (`cohort_loan_amount` 列)，前端组件渲染时分两块布局（左侧 KPI 列 + 右侧 heatmap）。
6. **MOB 计算**：`EXTRACT(YEAR FROM AGE(stat_date, disbursement_date)) * 12 + EXTRACT(MONTH FROM AGE(stat_date, disbursement_date))` —— DuckDB 标准。要求 stat_date 必须在 disbursement_date 月之后。

## 3. Vintage SQL 语义

### 3.1 Cumulative Ever Delinquent 语义

vintage cell `(cohort, mob, segment)` 的值定义：

> "在 cohort 月放款的贷款中，到 MOB 第 mob 月时，**至少有一天** overdue_days ≥ K 的 loan_id 数 / cohort total loan_id 数（同 segment）"

注意"至少有一天"—— 不是当前快照逾期，而是**累计有过逾期**。这是 hazard 模型口径，比 snapshot 视角更稳健。

### 3.2 SQL 模板（K=30 示例）

```sql
WITH loan_mob_max_dpd AS (
    -- 每个 (loan_id, mob) 的当月最大逾期天数
    SELECT 
        loan_id,
        DATE_TRUNC('month', disbursement_date) AS cohort,
        EXTRACT(YEAR FROM AGE(stat_date, disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(stat_date, disbursement_date)) AS mob,
        MAX(overdue_days) AS max_dpd_in_mob,
        -- 客群拆 dim（4 个候选之一，运行时由 composer 决定）
        ANY_VALUE({segment_dim}) AS segment
    FROM dws_loan_daily_snapshot
    WHERE loan_status IN ('NORMAL', 'OVERDUE')
        -- 限制 MOB 范围，避免极远期数据噪音
        AND EXTRACT(YEAR FROM AGE(stat_date, disbursement_date)) * 12 +
            EXTRACT(MONTH FROM AGE(stat_date, disbursement_date)) BETWEEN 0 AND 24
    GROUP BY loan_id, cohort, mob
),
loan_ever_delinquent AS (
    -- 累计：到 mob 之前任何月，max_dpd 是否 >= K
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
    -- 每 cohort × segment 的放款金额 + loan 数（参考列）
    SELECT 
        DATE_TRUNC('month', disbursement_date) AS cohort,
        {segment_dim} AS segment,
        COUNT(DISTINCT loan_id) AS cohort_loan_count,
        SUM(loan_amount) AS cohort_loan_amount
    FROM dws_loan_daily_snapshot
    WHERE stat_date = disbursement_date
    GROUP BY cohort, segment
)
SELECT 
    led.cohort,
    led.mob,
    led.segment,
    SUM(led.ever_delinquent) * 1.0 / cl.cohort_loan_count AS dpd_rate,
    cl.cohort_loan_amount AS cohort_amount,
    cl.cohort_loan_count AS cohort_count
FROM loan_ever_delinquent led
JOIN cohort_loans cl ON cl.cohort = led.cohort AND cl.segment = led.segment
GROUP BY led.cohort, led.mob, led.segment, cl.cohort_loan_amount, cl.cohort_loan_count
ORDER BY led.cohort, led.mob, led.segment;
```

**输出列**：
- `cohort`（DATE，月初）
- `mob`（INT，0-24）
- `segment`（STRING，客群值；不拆分时 = 'all'）
- `dpd_rate`（FLOAT，0-1）
- `cohort_amount`（DECIMAL，参考列：放款金额）
- `cohort_count`（INT，参考列：loan 数）

不拆客群时（无 segment_dim），`segment` 列填 'all'，前端隐藏切片器。

### 3.3 SQL 性能 + 数据量考虑

- 数据库现有 ~117K 日快照行，cohort（月）≤ 24 个，MOB ≤ 25 个，4 客群可能值 ≤ 5 个 → 单 metric 单 segment 输出最大 24 × 25 × 5 = 3000 行
- DuckDB 在本地跑 ~117K 行的 window function + GROUP BY，预计 < 1s
- 三个 metric (K=1/7/30) 用三次独立 SQL，前端按需调

## 4. 3 个 vintage metric 详细定义

### 4.1 共同结构

所有 3 个 metric 的 YAML 声明几乎相同，只有 `name` / `label` / `description` / 内部 K 阈值不同。共享 `valid_dimensions: [channel, product_type, income_level, credit_score_bin]`。

### 4.2 `vintage_d1plus_rate`

```yaml
- name: vintage_d1plus_rate
  label: "Vintage D1+ 率"
  description: "Vintage 视角累计有过 ≥1 天逾期的贷款占比（按 cohort × MOB）"
  synonyms: [D1+ vintage, vintage 1+ 逾期, vintage 早期表现]
  type: cohort
  sql_template: vintage_template  # 引用 _vintage_builder
  requires_params: [dpd_threshold]  # K=1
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
```

### 4.3 `vintage_d7plus_rate`

同上，K=7。description "≥7 天逾期"。

### 4.4 `vintage_d30plus_rate`

同上，K=30。description "≥30 天逾期"。

### 4.5 `_vintage_builder.py` 接口

```python
@dataclass(frozen=True)
class VintageSpec:
    name: str
    dpd_threshold: int  # 1 / 7 / 30
    valid_segment_dims: tuple[str, ...]  # ("channel", "product_type", "income_level", "credit_score_bin")

def build_vintage_sql(spec: VintageSpec, intent: ParsedIntent) -> str:
    """
    intent.dimensions 含 segment dim → 走客群拆 GROUP BY；不含 → segment='all'
    intent.filters 可含 segment dim 单值（同义于 dim+filter）
    intent.time_range 可限制 cohort 范围（如近 12 月 cohort）
    """
```

返回的 SQL 已经包含 `cohort` / `mob` / `segment` / `dpd_rate` / `cohort_amount` / `cohort_count` 6 列输出。

### 4.6 是否进 manifest 验证

是。每 metric 选 2 个 cohort × MOB cell 验值（如 `vintage_d30plus_rate` 的 cohort=2025-01 MOB=12 = 1.8% ± 0.5%）。共增 6 条 manifest entries。

## 5. heatmap 图表类型 + viz_picker 规则

### 5.1 ECharts heatmap option（`_heatmap_option`）

输入：6 列结果 `[cohort, mob, segment, dpd_rate, cohort_amount, cohort_count]`
处理：
- 仅取 `segment = <selected_value>` 行（默认 'all'）
- pivot 成 cohort × MOB 矩阵
- 颜色梯度：白（0%） → 黄（5%） → 红（>10%）
- 坐标轴：X = MOB（0-24），Y = cohort（按时间倒序，最新 cohort 在顶部）
- tooltip：cohort + MOB + dpd_rate + cohort_amount

```python
def _heatmap_option(columns, rows, selected_segment="all"):
    filtered = [r for r in rows if r[2] == selected_segment]
    cohorts = sorted({r[0] for r in filtered}, reverse=True)
    mobs = sorted({r[1] for r in filtered})
    cohort_to_idx = {c: i for i, c in enumerate(cohorts)}
    mob_to_idx = {m: i for i, m in enumerate(mobs)}
    data = [
        [mob_to_idx[r[1]], cohort_to_idx[r[0]], r[3]]
        for r in filtered
    ]
    return {
        "tooltip": {"position": "top", ...},
        "xAxis": {"type": "category", "data": [str(m) for m in mobs], "name": "MOB"},
        "yAxis": {"type": "category", "data": [str(c) for c in cohorts]},
        "visualMap": {"min": 0, "max": 0.10, "calculable": True,
                      "inRange": {"color": ["#ffffff", "#fffacd", "#dc2626"]}},
        "series": [{"type": "heatmap", "data": data}],
    }
```

### 5.2 viz_picker 规则

```python
_VINTAGE_METRIC_PREFIXES = ("vintage_",)

def _rule_heatmap(columns, rows, intent) -> tuple[str, dict] | None:
    """vintage metric 输出（6 列含 cohort/mob/segment/dpd_rate/cohort_amount/cohort_count）→ heatmap"""
    expected_cols = {"cohort", "mob", "segment", "dpd_rate", "cohort_amount", "cohort_count"}
    if set(columns) >= expected_cols and rows:
        if intent and any(m.startswith(_VINTAGE_METRIC_PREFIXES) 
                          for m in (intent.metrics or [])):
            return ("heatmap", build_echart_option(columns, rows, "heatmap"))
    return None
```

优先级：放在 funnel 之前（heatmap 比 funnel 更精确，仅 vintage 触发）。

## 6. 前端 Vintage 专用 view（vintage_view.py）

### 6.1 组件结构

```
┌─ Vintage 视图 (chart_type='heatmap' 时启用) ────────┐
│                                                     │
│  ┌─ 顶栏 ─────────────────────────────────────────┐ │
│  │ 客群拆: [全部 ▾]  视图: ●Heatmap ○Table         │ │
│  │ Small multiples: [开关]                          │ │
│  └─────────────────────────────────────────────────┘ │
│                                                     │
│  ┌─ 主区 ─────────────────────────────────────────┐ │
│  │ ┌─放款金额─┬─ MOB1   MOB2   MOB3 ... MOB24 ──┐ │ │
│  │ │ ¥1.2M   │ 0.1%   0.5%   1.2%  ...         │ │ │
│  │ │ ¥1.0M   │ 0.1%   0.4%   1.1%  ...         │ │ │
│  │ │ ...     │ ...                              │ │ │
│  │ └────────────────────────────────────────────┘ │ │
│  └─────────────────────────────────────────────────┘ │
│                                                     │
└─────────────────────────────────────────────────────┘
```

切换 small multiples → 主区改为 grid（2x2 或 1x4），每格一个 segment 的小 heatmap。

### 6.2 切片器逻辑

- 默认 segment='all'（不拆）
- 若 SQL 输出包含多个 segment 值，下拉枚举 + "all"
- 若 result_view 检测到 `expected_cols` 出现 → 路由到 `vintage_view.render(...)`，否则用现有 result_view

### 6.3 视图 toggle

- Heatmap：调 `_heatmap_option`，渲染为 ECharts
- Table：用现有 AG-Grid 渲染原始 6 列 result（带 cohort_amount 列在前）

### 6.4 放款金额参考列

Heatmap 视图：左侧用 NiceGUI label list（每行 cohort 对应一个金额，与 heatmap Y 轴对齐）。
Table 视图：原始 result 表第一列 `cohort_amount`（已格式化为 ¥X.XM）。

## 7. Planner prompt 扩展

`xs_abi/agents/prompts/planner.j2` metric 列表加：

```
- Vintage D1+/D7+/D30+ 率 (vintage_d1plus_rate / vintage_d7plus_rate / vintage_d30plus_rate)
  - 同义: vintage 表现, 三角图, cohort 累计逾期, vintage 早期/中期 表现
  - dimensions 必须含 cohort_dim, MOB 自动展开；客群拆请把客群 dim 放 dimensions
```

LLM 看到 "vintage / 三角图 / cohort 表现" 关键词 → 自动生成 `metrics=["vintage_dXplus_rate"], dimensions=["channel"]` 等 intent。

## 8. 实施任务拆分（粗）

10 个 milestone，~3-4 工作日：

| # | Milestone | 工时 | 依赖 |
|---|---|---|---|
| **M1** | `_vintage_builder.py` + 单元测试（mock spec 验证 SQL 生成）| 0.5d | 无 |
| **M2** | 3 个 vintage composer + 单测（DuckDB 实跑） | 0.5d | M1 |
| **M3** | `vintage.yml` 域 YAML（含 3 metric 声明）+ schema lint 通过 | 0.3d | M2 |
| **M4** | manifest.py 加 vintage 6 entries + verify 通过 | 0.3d | M3 |
| **M5** | `_heatmap_option` ECharts builder + 单测 | 0.4d | 无（与 M1-M4 并行） |
| **M6** | viz_picker 加 `_rule_heatmap` + 单测 | 0.2d | M5 |
| **M7** | `vintage_view.py` 前端组件（切片器 + toggle + 放款金额列） | 1.0d | M5 |
| **M8** | `result_view.py` 路由 + Planner prompt 加 vintage 关键词 | 0.3d | M7 |
| **M9** | 端到端 UAT（浏览器问 5 题：默认 vintage / 客群拆 / small multiples / heatmap-table 切换 / table 视图）| 0.5d | M1-M8 全 |
| **M10** | README + 顶部 quote 4d ✓ + 提交 | 0.2d | M9 |

**关键路径**：M1 → M2 → M3 → M4 → M9 → M10（含等 M7 完）= ~3 工作日
**并行**：M5/M6 与 M1-M4 完全独立；M7 与 M2 之后并行

### 8.1 推荐排期

| 工作日 | 主线 | 副线 |
|---|---|---|
| **D1** | M1 + M2 | M5 |
| **D2** | M3 + M4 | M6 + M7（启动）|
| **D3** | M7（完成）+ M8 | — |
| **D4** | M9 + M10 | — |

## 9. 风险点

| # | 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|---|
| 1 | Cumulative ever delinquent SQL 在 DuckDB 上跑慢（window function over partition by loan_id × ~117K rows） | 低-中 | M2 卡死 | 实测 DuckDB 跑；> 2s 时考虑预计算 mview |
| 2 | MOB 计算边界（disbursement 月内的 stat_date 算 MOB=0 还是 MOB=1）| 中 | 验收数字偏差 | spec 默认 MOB=0 即放款当月，业内一致 |
| 3 | 客群拆后 cohort_amount 重复计算（segment 值 NULL 的 loan）| 低 | 边界 cell 失真 | SQL 加 segment_dim IS NOT NULL filter |
| 4 | heatmap 颜色梯度（0-10% 区间）业务上是否合理 | 低 | 视觉效果 | demo 时调；可 toggle 不同色阶 |
| 5 | 前端 vintage_view 渲染时机（result_view 切换路由）| 中 | UI 卡顿 | 仅在 chart_type=heatmap 时切换；其他类型不受影响 |
| 6 | small multiples 在 4 客群 × 24 MOB × 24 cohort = ~2300 数据点下的渲染性能 | 低 | 客户端卡 | 用 ECharts 的 SVG 渲染（默认）；超过 2s 时切 canvas |

## 10. 验收清单

- [ ] `xs-abi schema lint` 通过 → "OK 6 域 19 metric"
- [ ] `pytest -v` 全过（现有 316 + vintage builder 单测 ~5 + composer ~9 + viz_picker rule ~3 + heatmap option ~3 = ~336）
- [ ] `xs-abi data verify` 通过（含 6 个新 vintage entries）
- [ ] 浏览器跑 5 题：
  - "消费贷的 vintage 表现" → heatmap 默认 segment=all
  - "vintage D30+ 按 income_level 拆" → 切片器出现
  - 切换 small multiples → 4 panel 同时显示
  - heatmap → table 切换
  - 切换 segment 值（如 channel=app）
- [ ] README 顶部 quote 加 "Phase 4d ✓ Vintage 矩阵"
- [ ] README 加 ## Phase 4d 段
- [ ] commit 链清晰（per-metric / per-component）

## 11. 不在 Phase 4d 范围（明确排除）

- ❌ 多 metric bundle 一次出（"放款情况" 概览，推 Phase 4e）
- ❌ 数据字典页 `/dictionary`（推 Phase 4e）
- ❌ bignumber 默认规则 / bar_stacked 触发完善 / 示例 chip（推 Phase 4e）
- ❌ vintage_charged_off_rate / vintage_recovery_rate / vintage_psi（推 Phase 4f）
- ❌ region / age_bin / gender / tag_group 客群拆（推 4f）
- ❌ MOB 步长可调（默认 1） / cohort 粒度切换（默认月）
- ❌ vintage 预测拟合（hazard 模型回归）

## 附录 A：Brainstorm 决策追溯

| Q | 决策 |
|---|---|
| Q1 渲染 | 切片器（默认）+ small multiples（toggle）+ heatmap/table（toggle）AB 融合 |
| Q2 客群维度 | 4 个：channel / product_type / income_level / credit_score_bin |
| Q3 网格 | cohort=月份 / MOB 步长=1 / 范围 0-24 / 左侧加放款金额参考列 |
| Q4 metric | 3 个：vintage_d1plus_rate / d7plus / d30plus（cumulative ever delinquent）|

## 附录 B：Phase 4 路线图（更新）

- Phase 4a ✓ A 路径扩展
- Phase 4b ✓ Validator + Refiner + 错误 UX
- Phase 4c ✓ 语义指标库扩充（5 域 / 18 metric / 4 chart）
- **Phase 4d ⏳ Vintage 矩阵分析（本文档）**
- Phase 4e ⏳ 演示打磨（图表触发完善 + 数据字典页 + KPI bundle）
- Phase 4f ⏳ 扩展 vintage（charged_off / region / age_bin 客群）+ Critic agent
- Phase 4g（前 4e）⏳ Benchmark 30 题 + Golden SQL 库
