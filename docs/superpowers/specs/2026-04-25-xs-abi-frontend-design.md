# XS_ABI 前端设计稿

- **版本**：1.0
- **日期**：2026-04-25
- **作者**：用户 + Claude
- **范围**：智能问数系统的 Web 前端（Phase 2 PoC + 后续扩展）
- **依据**：主设计稿 `2026-04-22-xs-abi-nl2sql-design.md` 决策 D-07（NiceGUI / 传统 BI 风）
- **配套 mockup**：`.superpowers/brainstorm/27592-1777092555/content/{baseline-layout,states-strip,agent-trace-detail}.html`

---

## 0. 摘要（TL;DR）

设计目标：在 NiceGUI 之上构建一个**单页传统 BI 风格**的智能问数界面，实现"自然语言提问 → 数据 + 图表 + Agent 可解释轨迹"的核心闭环。

关键决策：

1. **三栏布局**：左 240px 指标树+对话历史+输入 / 主区自适应 数据+图表+SQL+轨迹 Tab / 右 320px Agent 轨迹抽屉
2. **5 个核心状态**：初始空态 / 加载中 / A 路径成功 / Clarifier 反问 / C 路径未治理 / 执行失败
3. **Agent 轨迹可解释**：右侧抽屉默认折叠步骤摘要，点击单步展开看输入 / 输出 / YAML 引用 / 元信息
4. **暗色 SQL 代码框 + 浅色其他**：保留代码可读性
5. **YAML 引用 chip 暂不跳转**（Phase 2 仅展示文本，Phase 3 接入 anchor 跳转）
6. **展开模式：点击单个、自动收起其他**（保持信息密度）
7. **Phase 2 范围**：状态 1+3 必做（空态 + A 路径），状态 4-6 是 Phase 3+ 增量（Clarifier / C 路径 / 失败）

---

## 1. 范围

### 1.1 Phase 2 必须有的（Week 2）

- 单页 NiceGUI 应用
- 三栏布局骨架（含响应式塌缩到平板）
- 输入框 + 提交按钮（Enter 提交）
- 主区数据表格（AG-Grid）+ 图表（ECharts）切换
- 右侧 Agent 轨迹折叠时间线（不展开详情）
- 状态：初始空态、A 路径成功结果

### 1.2 Phase 3 增量（Week 3-4）

- 状态：Clarifier 反问、C 路径未治理警告、失败
- 加载中骨架（Agent 进度实时跳动）
- Agent 轨迹步骤展开详情（输入/输出/SQL 高亮/引用 chip）

### 1.3 Phase 5 增量（Week 5）

- 反馈按钮（👍/👎 写回 audit_log，触发 Golden SQL 候选）
- 历史对话持久化
- 导出（CSV / Excel / 截图）

### 1.4 不在范围（暂不做）

- 多轮对话上下文记忆（每次提问独立）
- 仪表盘保存 / 订阅 / 分享
- 移动端适配（仅桌面 + 平板）
- 多用户 / 权限管理 UI（生产再做）
- 暗色模式（金融 BI 通常浅色）
- YAML 文件在线编辑（开发期用 git 流程）

---

## 2. 总体布局

### 2.1 三栏结构

```
┌─────────────────────────────────────────────────────────────┐
│  XS_ABI · 智能问数 · 资产质量域                                │  顶栏（暂不实现，可选）
├──────┬──────────────────────────────────────┬───────────────┤
│ 240  │  自适应（主区）                        │  320  agent   │
│ 指标 │  ┌─ 用户提问 + 命中徽标 ─┐             │  执行轨迹     │
│ 树   │  ├─ Tab：表格 / 图 / SQL / 轨迹 ─┤    │  ▾ Planner    │
│      │  ├─ 上：AG-Grid ──────────┤          │  ▾ Linker     │
│ 对话 │  ├─ 下：ECharts ──────────┤          │  ▸ Composer   │
│ 历史 │  └─ 反馈 / 导出 / 耗时 ────┘           │  ▸ Validator  │
│      │                                        │  ▸ Executor   │
│ 输入 │                                        │  ▸ Viz Picker │
│ 框   │                                        │   折叠 / 展开 │
└──────┴──────────────────────────────────────┴───────────────┘
```

### 2.2 比例与响应式

- 桌面（≥ 1280px）：三栏齐开（240 / 自适应 / 320）
- 笔记本（1024-1279px）：右栏可折叠（默认展开），主区缩窄
- 平板（768-1023px）：左栏可折叠（默认折叠），通过左上"☰"按钮唤起；右栏需手动唤起
- 手机（< 768px）：暂不支持，提示用户使用桌面

### 2.3 顶栏（可选 / Phase 2 不做）

预留区域用于：项目切换 / 用户名 / 通知 / 帮助 / 退出。Phase 2 单用户单项目场景下不实现。

---

## 3. 主区：5 个核心状态

### 3.1 状态 1 - 初始空态（Empty）

**触发**：用户首次打开页面或按 ⌘+K 重置。

**内容**：
- 居中 `💬` icon + 主标题 "问点什么？"
- 副标题"用自然语言查 12 张银行表，30 个指标"
- 大输入框（占位提示举例：`例如：消费贷 M3+ 趋势按月看`）
- 推荐 chip 行（3-5 个高频指标快捷入口）
- "最近问过"区（基于 audit_log，Phase 5 实现，Phase 2 显示静态种子推荐）

### 3.2 状态 2 - 加载中（Generating）

**触发**：用户提交后到结果返回前（typically 1-3s）。

**内容**：
- 主区：用户提问保留在顶部，下方显示骨架占位（表格行 skeleton + 图表轮廓）
- 右侧 Agent 轨迹**实时跳动**：当前活跃 agent 显示蓝色脉动圆点，已完成的步骤变绿
- 取消按钮（右上角"× 取消"，发送 abort 信号到后端）
- Phase 2 简化：只显示"正在生成..."文字 + 进度条；Agent 实时跳动 Phase 3 实现

### 3.3 状态 3 - A 路径成功（Certified）

**触发**：Entity Linker 全部命中治理指标，Validator 一次通过。

**内容**：
- 顶部用户提问 + **绿色** `✓ 命中治理指标 · M3+ 逾期率 v1.0 · certified` 徽标
- Tab 默认在"📊 数据表格"
- 主区上下双栏：上面 AG-Grid（带排序、复制、CSV 导出），下面 ECharts（自动选型）
- 底部反馈栏：`这次答得对吗?` 👍 / 👎 + 耗时 + 下钻 + 导出

### 3.4 状态 4 - Clarifier 反问（Needs Clarification）

**触发**：Entity Linker 命中带 `ambiguity_flags` 的 metric（如"不良率"→ M3+/M6+）或 Planner 标记 `needs_clarification=true`。

**内容**：
- 用户问题保留
- **黄色**警示卡（`fffbeb` 背景 + `f59e0b` 左边框）：
  - 标题 "🤔 需要确认"
  - 自然语言解释（来自 metric.ambiguity_flags.reason）
  - **选项化按钮**：用户点选项触发二次提交，不让用户重写问题
- 数据来源：`asset_quality.yml#ambiguity_flags`

**关键 UX 决策**：选项数量 ≤ 4 个，超过时降级为下拉菜单。每个选项有可读 label。

### 3.5 状态 5 - C 路径未治理（Uncertified）

**触发**：Entity Linker 完全未命中或 Composer 走 LLM 自由生成路径。

**内容**：
- 用户问题保留
- **红色**警示卡（`fef2f2` 背景 + `ef4444` 左边框）：
  - 标题 "⚠️ 非治理指标 · 仅供参考"
  - 说明 "此查询走 LLM 自由生成（C 路径）。SQL 已通过 4 层校验，但口径未经治理审核。请核对再使用。"
- **数据照常显示**（不挡路），表格 + 图表
- 底部多一个"📝 提交治理"按钮：把这个问题打入候选列表，分析师 review 后写入 YAML

### 3.6 状态 6 - 执行失败（Failed）

**触发**：Refiner 重试 3 轮后仍 Validator 失败 / Executor 抛错 / 用户问题超出系统能力。

**内容**：
- 用户问题保留
- **红色**错误卡：
  - 标题 "❌ 无法生成结果"
  - 列出失败原因（来自 Validator/Executor 错误信息，自然语言化）
  - 列出 Refiner 重试次数 (`3/3`)
- **可点击改写建议**：基于错误类型给具体的可点 SQL/问题模板
- 底部："耗时 X.Xs · 3 轮 refine · 查看 Agent 轨迹" 链接

---

## 4. 左侧栏

### 4.1 指标树

- 按 domain 折叠：资产质量 / 模型策略 / 催收 / 客群
- 每个 metric 节点显示 label，hover 显示 description tooltip
- 点击 metric → 自动填入输入框 `"<metric label>"`
- certified 节点带 ✓ 标识，未 certified 灰色
- Phase 2 静态展示，不接入实时 lint 状态

### 4.2 对话历史

- 显示最近 N=5 条问题（仅文字，不存结果）
- 点击 → 重新提交该问题
- Phase 2 仅当前会话内存（刷新即清空）；Phase 5 接入 audit_log

### 4.3 输入框

- ⌘+K / Ctrl+K 快捷键聚焦
- Enter 提交，Shift+Enter 换行
- 多行高度自适应，最大 4 行

---

## 5. 主区组件细节

### 5.1 AG-Grid 数据表

**Phase 2 必须**：
- 列排序（点击表头）
- 数字列右对齐 + tabular-nums 等宽
- 行复制（右键菜单）
- CSV 导出（右上角按钮）
- 行高 28px，紧凑模式（金融分析师习惯）
- 表头粘性（滚动时保留）

**Phase 3+ 可选**：列筛选、列分组、单元格格式化（百分比/货币/日期）、行展开看明细

### 5.2 ECharts 图表

**Phase 2 必须的图表类型**（Viz Picker 规则匹配）：
- 1 行 1 列数值 → KPI 卡片
- 时间列 + 数值列 → 折线图
- 分类列 + 数值列（≤10 类）→ 柱状图
- 分类列 + 数值列（> 10 类）→ 表格 + top-10 条形

**Phase 3+ 增量**：散点图、堆叠柱、热力图、vintage 多线、桑基图、PSI 漂移对比

**主题**：
- 浅色背景 `#fff`
- 主色 `#2563eb`（与 BI 风一致）
- 网格线 `#e5e7eb`
- 字体 `tabular-nums` for axes

### 5.3 SQL 视图

- 暗色代码框（`#1e293b` 背景）+ 语法高亮
- 关键字 `#c084fc`（紫）/ 字符串 `#fde047`（黄）/ 函数 `#7dd3fc`（青）
- 顶部 "📋 复制 SQL" 按钮
- 显示路径标签（A 路径 / C 路径）

### 5.4 Agent 轨迹 Tab（主区版）

主区 Tab 里的"Agent 轨迹"和右侧抽屉是**同一份数据的不同呈现**：
- 主区 Tab：fullscreen 横向流程图，方便看整体
- 右侧抽屉：纵向时间线，方便边看结果边查轨迹

Phase 2 可只做右侧抽屉，主区 Tab Phase 3+ 实现。

---

## 6. 右侧抽屉：Agent 轨迹

### 6.1 折叠态（默认）

每个 agent 一行：
- 状态圆点（绿成功 / 蓝当前 / 灰待处理 / 红失败）
- agent 名 + 编号
- 一句摘要（最关键的产出）
- 耗时
- ▸ / ▾ 展开/折叠箭头

### 6.2 展开态（点击 agent 后）

每个 agent 展开后展示 4 类信息：

#### ① 输入
- 来自上一个 agent 的 state 字段
- 高亮 metric / filters / SQL 等核心字段
- 等宽字体

#### ② 输出
- 本 agent 产出
- 类型 specific：
  - **Composer**：完整 SQL（暗色框 + 语法高亮 + 复制按钮）
  - **Linker**：命中条目 + 分数 + 同义词来源
  - **Validator**：4 层校验结果（语法/schema/指纹/EXPLAIN）
  - **Executor**：行数/耗时/沙箱状态
  - **Viz Picker**：选型规则 + ECharts option 摘要

#### ③ 引用
- chip 形式，蓝色描边 + 浅蓝背景
- 内容：`📄 asset_quality.yml#overdue_rate_m3` / `🏷️ default_filter: ...`
- **Phase 2**：纯展示文本
- **Phase 3+**：点击跳转到 YAML 文件 anchor（在新 tab 打开 GitHub blob）

#### ④ 元信息
- 耗时
- 路径（A / C）
- 是否调用 LLM（A 路径标记 "未过 LLM" 绿标，C 路径标记 "LLM" 橙标）

### 6.3 展开模式

- 点击单个 agent → 自动展开该项 + 自动折叠其他已展开项（一次只展开一个）
- 双击 → 切到主区"Agent 轨迹"Tab 全屏看
- 顶部"⊟ 折叠"按钮 → 收起整个抽屉到右边缘 icon

### 6.4 顶栏

- 总耗时（如 "总耗时 1.21s · 9 步 · 全部成功"）
- "↗ 导出"（复制整条轨迹为 JSON / Markdown，便于 share）
- "⊟ 折叠"

---

## 7. 视觉风格

### 7.1 调色板（金融 BI 标准）

| 用途 | 颜色 |
|---|---|
| 主背景 | `#ffffff` |
| 次背景（侧栏 / header） | `#fafafa` |
| 边框 | `#e5e7eb` |
| 主文字 | `#111827` |
| 次文字 | `#6b7280` / `#9ca3af` |
| 主色（按钮/链接/选中态） | `#2563eb` |
| 成功（A 路径 / certified） | `#10b981` / 背景 `#ecfdf5` |
| 警告（Clarifier） | `#f59e0b` / 背景 `#fffbeb` |
| 错误（C 路径 / 失败） | `#ef4444` / 背景 `#fef2f2` |
| 代码框背景 | `#1e293b` |
| 代码框文字 | `#e2e8f0` |

### 7.2 字号

- 主标题（用户提问）：14px
- 正文 / 表格：12px
- 辅助文字 / chip：10-11px
- 数字：tabular-nums（等宽，便于对齐）

### 7.3 间距 / 密度

- 信息密度偏高（金融分析师惯用）
- AG-Grid 行高 28px（紧凑）
- 卡片 padding 12-16px
- 抽屉宽度 320px

### 7.4 字体

- 主字体：系统默认 + PingFang SC 中文回退
- 等宽：JetBrains Mono / Menlo / Monaco
- 数字：使用 `font-feature-settings: "tnum"` 等宽数字

---

## 8. 交互流程

### 8.1 第一次提问

```
用户聚焦输入框 → 输入"消费贷 M3+ 趋势"
↓
按 Enter 提交
↓
状态切到"加载中"（Phase 2 进度条 / Phase 3 实时 agent 跳动）
↓
1-3s 后 Orchestrator 返回 final state
↓
状态切到"A 路径成功"（如命中 certified）/ "C 路径"（如未命中）
↓
主区显示 表格 + 图表，右侧轨迹自动滚到底部
```

### 8.2 Clarifier 反问流程

```
用户问"看一下不良率"
↓
Planner 解析 → ambiguity_flags 触发 → 路由到 Clarifier
↓
状态切到"Clarifier 反问"（黄色警示卡）
↓
用户点"M3+ 逾期率"按钮
↓
内部把选项作为 follow-up message 提交，意图明确化
↓
正常走 A 路径流程
```

### 8.3 Refiner 重试流程

```
SQL Composer C 路径生成 SQL
↓
Validator 失败（如 EXPLAIN 报错）
↓
Refiner 拿错误信息重写 → 提交给 Validator（第 1 轮）
↓
（最多 3 轮）
↓
成功：进入 Executor / 失败：状态切到"执行失败"
```

**Phase 2 简化**：Refiner 在加载状态期间内部循环，用户只看到最终结果。Phase 3 在加载界面实时显示重试进度（"第 2/3 轮 refine 中..."）。

### 8.4 反馈闭环（Phase 5）

```
用户看完结果 → 点 👍
↓
后端 audit_log 写入 feedback=positive
↓
触发 golden SQL candidate 流程（写入 candidates 表，status=draft）
↓
（独立流程）每周 review，approved 后写入 golden_sql/*.yml + 重建索引
```

---

## 9. 文件结构（NiceGUI app/）

```
xs_abi/
└── app/
    ├── __init__.py
    ├── main.py                         # NiceGUI 入口 (ui.run)
    ├── state.py                        # 全局应用状态 (current_query, history, agent_trace)
    ├── api.py                          # 调用 LangGraph orchestrator 的桥接层
    ├── components/
    │   ├── __init__.py
    │   ├── sidebar_left.py             # 指标树 + 对话历史 + 输入
    │   ├── sidebar_right.py            # Agent 轨迹抽屉
    │   ├── result_view.py              # 主区 Tab 容器
    │   ├── result_table.py             # AG-Grid 包装
    │   ├── result_chart.py             # ECharts 包装 + Viz Picker 调用
    │   ├── result_sql.py               # SQL 高亮显示
    │   ├── result_trace.py             # Agent 轨迹（主区版）
    │   ├── agent_step.py               # 单个 agent step 卡片（折叠/展开）
    │   ├── empty_state.py              # 初始空态
    │   ├── loading_state.py            # 加载状态
    │   ├── clarification_card.py       # Clarifier 反问卡
    │   ├── uncertified_warning.py      # C 路径未治理警告
    │   └── failure_card.py             # 失败 + 改写建议
    └── theme.py                        # 调色板 / 字体 / Quasar 主题配置
```

---

## 10. 与后端的契约

UI 通过 `xs_abi/app/api.py` 调用 backend。Phase 2 同进程调用，Phase 3+ 可拆为 FastAPI HTTP 接口。

主要 API：
- `submit_query(text: str) -> AsyncIterator[StateUpdate]` — 流式返回 agent 进度 + 最终结果
- `get_metric_tree() -> list[DomainNode]` — 静态加载语义层
- `get_history(limit: int) -> list[QueryRecord]` — 对话历史
- `submit_feedback(query_id: str, kind: Literal["up","down"], note: str = "")` — 反馈

`StateUpdate` 是 LangGraph 的事件流：
```python
@dataclass
class StateUpdate:
    kind: Literal["agent_started", "agent_completed", "final_result", "error"]
    agent: str | None  # planner/clarifier/...
    payload: dict
    timestamp: float
```

---

## 11. 风险与未决事项

### 11.1 风险

| 风险 | 缓解 |
|---|---|
| NiceGUI 在 9 agent 流式更新场景下性能未知 | Phase 2 测试到 100 个 agent step 频率，必要时降级为整体一次刷新 |
| ECharts 自动选型规则覆盖不全（异常结果集形状）| Viz Picker 兜底显示纯表格 + 手动选图表类型按钮 |
| 中文文本宽度对齐（金额/百分比） | 使用 `font-feature-settings: "tnum"` 等宽数字 |
| 大数据量结果表（>1k 行）渲染卡顿 | AG-Grid 分页 / 虚拟滚动；> 10k 行截断并提示 |

### 11.2 未决事项

- 顶栏要不要做？项目切换 / 用户名 / 帮助入口（Phase 2 不做，Phase 3 视需要）
- "最近问过"用 audit_log 还是 localStorage？前者跨设备同步，后者无后端依赖
- ECharts 还是 G2？G2 国内更熟悉，但 ECharts 生态更广。Phase 2 用 ECharts，Phase 3 重新评估
- 多用户场景下输入框历史是否要按用户隔离

---

## 12. 决策摘要

| 编号 | 决策 | 选项 | 理由 |
|---|---|---|---|
| FE-01 | 框架 | NiceGUI（已锁，主 spec D-07）| Python 单栈 + Quasar 组件 |
| FE-02 | 数据表 | AG-Grid（已锁）| 专业 BI 用户习惯 |
| FE-03 | 图表 | ECharts（已锁）| 国内事实标准，金融场景配色丰富 |
| FE-04 | 布局 | 三栏 240/main/320 | 传统 BI 风 |
| FE-05 | Agent 轨迹 | 右侧可折叠抽屉 | 不抢主视野但快速查看 |
| FE-06 | SQL 显示 | 暗色代码框 + 语法高亮 | 标准做法 |
| FE-07 | YAML chip | 文本 (Phase 2) → 跳转 (Phase 3+) | 渐进增强 |
| FE-08 | 展开模式 | 点击单个，自动收起其他 | 信息密度优先 |
| FE-09 | 顶栏 | 不做（Phase 2）| 单用户单项目场景 |
| FE-10 | 暗色模式 | 不做 | 金融 BI 浅色主流 |
| FE-11 | 移动端 | 不做（Phase 2）| 桌面分析师场景 |
| FE-12 | 多轮对话 | 不做（Phase 2）| 简化 PoC |
| FE-13 | Phase 2 必备 | 三栏骨架 + AG-Grid + ECharts + 空态 + A 路径 + 折叠轨迹 | 验证核心闭环 |
| FE-14 | Phase 3 增量 | 4 状态（loading/clarifier/uncertified/failed）+ 轨迹展开详情 | 可解释性 |
| FE-15 | Phase 5 增量 | 反馈闭环 + 历史 + 导出 | 长期价值 |

---

*—— 前端设计稿 END ——*
