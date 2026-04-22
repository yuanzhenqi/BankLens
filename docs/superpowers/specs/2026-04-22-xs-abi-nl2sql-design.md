# XS_ABI 银行消金智能问数系统 · 设计稿

- **版本**：1.0
- **日期**：2026-04-22
- **作者**：用户（模型策略分析师）+ Claude
- **定位**：PoC 阶段的完整架构设计
- **范围**：本地 Demo，用轻量化 DB 模拟 Hive/Spark；预留生产化接口

---

## 0. 摘要（TL;DR）

面向银行消金部门的**智能问数系统 PoC**，核心诉求是"接近 100% 准确的 NL2SQL + 业务语义理解 + 多 agent 协作 + 图表 + 数据安全"。

架构关键决策：

1. **主路径 = 预定义语义层（YAML-driven metrics layer）**，治理指标走纯模板 SQL 组装（不过 LLM）保证 100% 准确；**副路径 = RAG + LLM 自由生成**，处理长尾未治理问题，结果打"未治理"标。
2. **Orchestrator + 9 Agent（LangGraph 编排）**：Orchestrator / Clarifier / Planner（含 Schema Selector）/ Entity Linker / Value Linker / SQL Composer / Validator / Refiner / Executor / Viz Picker（共 10 个节点，其中 Validator ↔ Refiner 形成 ≤3 轮修复循环）。Critic Agent 架构预留、PoC 不实现。
3. **业务范围**：资产质量/风险 + 模型策略监控 + 催收 + 客群，**12 张表 + 30 个核心指标**。
4. **底层**：PoC 用 DuckDB（只读），生产通过 `DataWarehouseAdapter` 抽象切 Hive/Spark；SQL 方言用 sqlglot 自动 transpile。
5. **UI**：NiceGUI（传统 BI 风格：左侧指标树 + 主区 AG-Grid + ECharts，右抽屉展示 agent 执行轨迹）。
6. **LLM**：统一走 OpenAI 兼容协议，`base_url + api_key + model` 可配置；任意厂商/本地部署无缝切换。
7. **准确度保障**：Golden SQL 分层检索 + 200 题 Benchmark + A 路径内准确率承诺逼近 100%（PoC ≥ 98%，生产 100%）。
8. **沙箱**：L1（SQL AST 白名单）+ L2（资源限制）+ L3（表/列白名单）+ L5（审计日志）；L4/L6/L7/L8 留钩子。
9. **主要借鉴**：WrenAI（语义层骨架）+ SuperSonic（多 agent + 中文 Schema Mapper）+ Dataherald（Golden SQL 机制）+ MAC-SQL/CHESS（Refiner/Critic 思想）+ SQLBot（术语库/SQL 示例 YAML/图表）+ Vanna（冷启动脚手架）。

---

## 1. 背景与目标

### 1.1 用户画像
- **角色**：银行消金部门模型策略分析师
- **日常工作**：用 BI 看授信、支用、放款、风险、资产质量、贷后催收；看模型策略相关的客群质量、模型监测
- **痛点**：BI 仪表盘固定，灵活查询慢；指标口径在多人间易漂移；模型监控需要串联多张表手工写 SQL

### 1.2 项目目标（PoC）
建立一个**能用自然语言提问、输出可信数据与图表、多 agent 协作、理解业务语义**的问数系统，目的是：
- 验证架构可行性（技术 PoC）
- 验证业务价值（给领导 demo）
- 为后续生产化奠定可扩展的语义层和评测体系

### 1.3 不在范围内（Out of Scope）
- 多租户、组织权限、行列级权限细化（生产再补）
- 真实 Hive/Spark 集群接入（PoC 用 DuckDB，但架构已适配）
- 模型微调、自有 LLM 训练（用现成 API）
- 完整 BI 功能（仪表盘订阅、报表分发、数据血缘可视化等）

---

## 2. 需求与约束

### 2.1 功能需求
| FR | 说明 |
|---|---|
| FR-1 | 支持自然语言（中文）提问，返回结构化结果 + 图表 |
| FR-2 | 理解业务语义（指标、维度、同义词、口径歧义） |
| FR-3 | 多 agent 协作，执行链路可视化 |
| FR-4 | 支持资产质量/风险、模型策略、催收、客群四域 |
| FR-5 | 生成 SQL 接近 100% 准确（治理指标路径） |
| FR-6 | 自动选图表类型（柱 / 线 / 饼 / 散点 / KPI / 热力） |
| FR-7 | 用户反馈闭环（👍/👎/修正）写回优化 |
| FR-8 | Benchmark 驱动的准确率回归 |

### 2.2 非功能需求
| NFR | 目标值（PoC）|
|---|---|
| P50 响应时间 | ≤ 8s |
| P95 响应时间 | ≤ 20s |
| 总执行准确率 | ≥ 85% |
| A 路径内准确率 | ≥ 98%（目标 100%）|
| A 路径命中率 | ≥ 70% |
| 数据安全 | L1+L2+L3+L5 四层沙箱 |
| 扩展性 | 新增一张表 = 改 1 个 YAML 文件，零代码改动 |

### 2.3 技术约束
- Python 3.11+ 单语言栈（除前端 NiceGUI 用到 Quasar/Vue 组件）
- LLM 走 OpenAI 兼容协议，不绑定厂商
- 所有数据在本地 DuckDB，不出外网（LLM API 例外）

---

## 3. 总体架构

### 3.1 四层分层

```
┌─────────────────────────────────────────────────────────┐
│  Layer 1  交互层（NiceGUI）                               │
│  左：指标树 + 对话框 / 主：AG-Grid + ECharts / 右：Agent 轨迹 │
└─────────────────────────────────────────────────────────┘
                         ↕
┌─────────────────────────────────────────────────────────┐
│  Layer 2  Agent 编排层（LangGraph）                       │
│  Orchestrator + 9 Agents                                 │
└─────────────────────────────────────────────────────────┘
                         ↕
┌─────────────────────────────────────────────────────────┐
│  Layer 3  知识与语义层                                    │
│  语义层 YAML + ChromaDB 向量库 + LLM 适配层                │
└─────────────────────────────────────────────────────────┘
                         ↕
┌─────────────────────────────────────────────────────────┐
│  Layer 4  数据与执行层                                    │
│  DataWarehouseAdapter（DuckDB / Hive / Spark）+ 沙箱执行器 │
└─────────────────────────────────────────────────────────┘
```

### 3.2 技术选型

| 层 | 组件 | 选型 | 备选 |
|---|---|---|---|
| UI | 前端 | NiceGUI（Python + Quasar）| Streamlit / Dash |
| UI | 数据表格 | AG-Grid | — |
| UI | 图表 | ECharts | Plotly |
| Agent | 编排 | LangGraph | LangChain AgentExecutor |
| 知识 | 向量库 | ChromaDB | Qdrant / Milvus（生产）|
| 知识 | Embedding | bge-m3 / bge-large-zh-v1.5 | OpenAI text-embedding-3 |
| 知识 | 重排 | bge-reranker-v2-m3 | — |
| LLM | 协议 | OpenAI 兼容 | — |
| LLM | PoC 默认 | 按 env 配置 | DeepSeek / Claude / GPT-4o / Qwen |
| 数据 | PoC DB | DuckDB（read_only）| SQLite |
| 数据 | 生产 DB | Hive / Spark | 通过 Adapter 抽象 |
| 数据 | 方言 | sqlglot transpile | — |
| SQL 校验 | AST | sqlglot | — |
| 审计 | 日志存储 | SQLite | — |
| 语义层 | 格式 | YAML + Pydantic | — |

### 3.3 目录结构

```
xs_abi/
├── app/                    # NiceGUI 入口
│   ├── main.py
│   ├── components/
│   │   ├── metric_tree.py
│   │   ├── chat_panel.py
│   │   ├── result_view.py       # AG-Grid + ECharts tab
│   │   └── agent_trace.py        # 右侧抽屉
│   └── state.py
├── agents/                 # 9 个 agent
│   ├── orchestrator.py
│   ├── clarifier.py
│   ├── planner.py          # 含 Schema Selector 子步骤
│   ├── entity_linker.py
│   ├── value_linker.py
│   ├── sql_composer.py     # A 路径纯模板 / C 路径 LLM
│   ├── validator.py
│   ├── refiner.py
│   ├── executor.py
│   └── viz_picker.py
├── semantic/
│   ├── models/             # YAML 按 domain 分文件
│   │   ├── asset_quality.yml
│   │   ├── collection.yml
│   │   ├── model_monitor.yml
│   │   └── customer.yml
│   ├── templates/          # 复杂指标的 Jinja 模板
│   │   ├── vintage.sql.j2
│   │   ├── psi.sql.j2
│   │   └── migration.sql.j2
│   ├── golden_sql/         # Golden SQL 按 domain 分文件
│   │   ├── asset_quality.yml
│   │   ├── collection.yml
│   │   └── ...
│   ├── loader.py           # Pydantic 校验 + 热加载
│   └── compiler.py         # metric → SQL 编译
├── knowledge/
│   ├── vector_store.py     # ChromaDB 封装
│   ├── schema_index.py     # 表/列 embedding
│   ├── terminology.py      # 术语库（抄 SQLBot）
│   ├── golden_sql.py       # 分层检索
│   └── business_rules.py   # 自然语言业务规则
├── llm/
│   ├── base.py             # OpenAI 兼容协议接口
│   ├── client.py           # 统一客户端
│   └── prompts/            # 版本化 prompt 模板
│       ├── planner.j2
│       ├── clarifier.j2
│       ├── sql_composer_c.j2
│       ├── refiner.j2
│       └── viz_picker.j2
├── data/
│   ├── adapter/
│   │   ├── base.py         # DataWarehouseAdapter 接口
│   │   ├── duckdb.py
│   │   ├── hive.py         # 占位，生产实现
│   │   └── spark.py        # 占位，生产实现
│   ├── sandbox/
│   │   ├── ast_whitelist.py    # L1
│   │   ├── resource_limits.py  # L2
│   │   ├── acl.py              # L3
│   │   └── audit.py            # L5
│   └── seed/               # 造数脚本
│       ├── build.py
│       ├── config.yml
│       ├── generators/
│       ├── rules/
│       └── ground_truth/
├── benchmark/
│   ├── questions.jsonl     # 200 题
│   ├── evaluate.py
│   └── reports/
├── tools/
│   ├── schema_init.py      # xs-abi schema init <table>
│   ├── schema_lint.py      # xs-abi schema lint
│   └── benchmark_run.py    # xs-abi benchmark run
├── tests/
├── duckdb/                 # PoC 数据库文件
├── logs/                   # SQLite 审计日志
├── .env.example
└── pyproject.toml
```

---

## 4. Agent 层设计

### 4.1 共享状态

所有 agent 读写同一个 `QueryState`（LangGraph 标准模式）：

```python
class QueryState(BaseModel):
    # 用户输入
    user_query: str
    conversation_history: list[Message]
    
    # Planner 产出
    parsed_intent: ParsedIntent | None
    schema_snippet: list[TableSchema]  # 裁剪后的 schema
    
    # Linker 产出
    linked_entities: LinkedEntities | None
    linked_values: LinkedValues | None
    sql_path: Literal["A", "C"] | None
    
    # Composer / Validator / Executor
    generated_sql: str | None
    validation_errors: list[ValidationError]
    refine_count: int = 0
    execution_result: ExecutionResult | None
    execution_error: str | None
    
    # Viz
    chart_config: ChartConfig | None
    
    # 追踪
    agent_trace: list[AgentStep]
    needs_clarification: bool = False
    clarification_question: str | None
```

### 4.2 Orchestrator（编排器）

- **非 LLM**，LangGraph 图入口
- 路由逻辑：
  ```
  start → planner
        → clarifier (if intent unclear) → wait for user
        → entity_linker → value_linker
        → sql_composer (A or C)
        → validator
        → refiner (if invalid, ≤3 rounds) → validator
        → executor
        → refiner (if exec error, ≤3 rounds) → validator
        → viz_picker → end
  ```
- 会话记忆：保存最近 5 轮对话到 `conversation_history`，供 Planner 用

### 4.3 Planner（含 Schema Selector）

| 项 | 内容 |
|---|---|
| 职责 | 把自然语言拆成结构化意图 |
| 输入 | `user_query`, `conversation_history`, Schema Selector 检索到的 top-k 表 |
| 输出 | `ParsedIntent { metrics, dimensions, filters, time_range, granularity, sort, limit, needs_clarification, ambiguity_points }` |
| Schema Selector | embedding 召回 top-10 表 + top-20 列；叠加语义层 metric 硬链接；裁剪后塞 prompt |
| 失败兜底 | JSON 解析失败 retry 1；意图模糊 → Clarifier |

### 4.4 Clarifier

| 项 | 内容 |
|---|---|
| 职责 | 生成反问问题 |
| 触发条件 | Planner 标记 `needs_clarification=true` 或 Entity Linker 命中有 `ambiguity_flags` 的 metric |
| 输出 | 反问字符串发给用户 |
| 典型场景 | "逾期率" → "M1+/M3+/M6+？"；"上月" → "自然月 or 滚动 30 天？" |

### 4.5 Entity Linker

| 项 | 内容 |
|---|---|
| 职责 | metric/dimension 名字 → 语义层正式 ID |
| 三路召回 | ① YAML synonyms 精确匹配 ② 术语库 embedding ③ BM25 |
| 重排 | bge-reranker-v2-m3 |
| 输出 | `LinkedEntities { metrics:[{name, semantic_id, certified, score}], dimensions, unmatched }` |
| 兜底 | 全部未命中 → C 路径；部分未命中 → "含未治理部分"标 |

### 4.6 Value Linker

| 项 | 内容 |
|---|---|
| 职责 | 过滤条件**值**映射到底表真实枚举（"M3+" → `overdue_days >= 90`）|
| 技术 | YAML `dimensions[].values[].aliases` 精确匹配；未预定义值走 embedding 匹配列采样数据 |
| 输出 | `LinkedValues { filter_sql_fragments: [...] }` |
| 兜底 | 匹配不上 → warning + 透传；严重不匹配 → Clarifier |

### 4.7 SQL Composer

| 项 | 内容 |
|---|---|
| 职责 | 产出 SQL |
| **A 路径（纯模板，不调 LLM）** | 从语义层 YAML 读 metric.numerator/denominator + 维度 + 过滤条件，按 `type` 分派：simple/ratio → 直接拼 SELECT；cohort/stability/transition → Jinja 模板渲染 |
| **C 路径（LLM 生成）** | LLM + top-5 golden SQL few-shot + schema_snippet + business_rules 上下文；structured output 约束 |
| 输出 | `generated_sql`, `sql_path`, `sql_rationale` |

**关键约束**：A 路径**禁止调 LLM**（避免幻觉），这是 100% 准确率的基石；C 路径输出必须经 Validator 4 层校验。

### 4.8 Validator（四层校验）

| 层 | 检查 | 工具 |
|---|---|---|
| ① 语法 | AST parse 成功、只允许 SELECT、禁 DDL/DML/系统函数 | sqlglot |
| ② Schema | 所有引用的表/列在白名单内（白名单从 YAML 派生）| 自建 |
| ③ 语义层合规 | A 路径 SQL 的结构指纹必须匹配 metric 模板 | 自建 AST 指纹 |
| ④ EXPLAIN 干跑 | DuckDB `EXPLAIN` 预检查可执行性 | DuckDB |

任意层失败 → Refiner。

### 4.9 Refiner

- 输入：原 SQL + 具体错误 + `parsed_intent`
- 规则：**只允许改 SQL，不允许改意图**
- 上限：3 轮；超限返回"无法生成，建议澄清"

### 4.10 Executor

- 沙箱执行：
  - L1：AST 最终校验（双保险）
  - L2：超时 30s、结果集上限 10 万行、自动注入 LIMIT
  - L3：表/列白名单二次校验
  - L5：审计日志写入 SQLite
- 输出：`ExecutionResult { columns, rows, row_count, duration_ms, truncated }` 或 `execution_error`

### 4.11 Viz Picker

- **规则为主**（由 Composer 产出的结果集形状决定）：
  - 1 行 1 列数值 → KPI 卡片
  - 时间列 + 数值列 → 折线图
  - 分类列 + 数值列（≤10 类）→ 柱状图；>10 → 表格 + top-10 条形
  - 两数值列 → 散点图
  - 分类 + 时间 + 数值 → 多线折线 / 堆叠柱
  - 百分比 → y 轴格式化
  - vintage/账龄 → 指定折线，x 轴 MOB
- 规则无法匹配 → LLM 兜底
- 全失败 → 只显示表格

---

## 5. 语义层设计

### 5.1 YAML 六段结构

```yaml
domain: <name>
owner: <email>
version: <semver>
description: <text>

entities: [...]        # 业务对象 + 主键
datasources: [...]     # 物理表绑定 + 字段说明
dimensions: [...]      # 维度 + 值映射
metrics: [...]         # 指标
joins: [...]           # 表连接
business_rules: [...]  # 自由文本规则（RAG 用）
```

### 5.2 Metric 字段规范

```yaml
metrics:
  - name: overdue_rate_m3
    label: "M3+ 逾期率"
    description: <text>
    synonyms: [...]               # 同义词
    ambiguity_flags:              # 歧义标记，触发 Clarifier
      - term: "不良率"
        reason: ...
        clarify_with: ...
    type: ratio                    # simple / ratio / cohort / stability / transition
    numerator:
      sql: "SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)"
      datasource: dws_loan_daily_snapshot
    denominator:
      sql: "SUM(principal_balance)"
      datasource: dws_loan_daily_snapshot
    format: percent
    precision: 4
    default_filters:               # 强制过滤（如剔除核销）
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [...]        # 允许交叉维度白名单
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: <email>
    certified: true
    version: "2.1"
    business_rules: [...]
    examples:                      # 典型 Q-SQL，会作为 golden SQL 种子
      - question: ...
        sql: ...
```

### 5.3 复杂指标通过 Jinja 模板组装

| type | 模板 | 参数 |
|---|---|---|
| `cohort`（vintage） | `vintage.sql.j2` | cohort_by, observation_metric, max_mob |
| `stability`（PSI）| `psi.sql.j2` | feature_name, base_period, compare_period, bins |
| `transition`（迁徙）| `migration.sql.j2` | from_stage, to_stage, period_length |

**关键约束**：这三种复杂指标**不让 LLM 生成 SQL**，由 SQL Composer A 路径按 `type` 分派到对应模板，参数从 `parsed_intent` 填入。

### 5.4 加载与热更新

- 启动时 Pydantic schema 校验；失败则启动失败
- 文件 watcher 监听变更 → 重建向量索引（约 5 秒）
- 每个 metric 有 `version` 字段；口径变更时旧版标 deprecated，审计日志记录命中版本

### 5.5 业务表 + 指标清单

#### 12 张表

| 域 | 表 | 类型 | 行数估算 |
|---|---|---|---|
| 业务 | `dws_loan_daily_snapshot` | 事实快照（日）| 300 万 |
| 业务 | `dwd_repayment_record` | 还款流水 | 30 万 |
| 业务 | `dim_customer` | 客户维度 | 1 万 |
| 业务 | `dim_product` | 产品维度 | 20 |
| 业务 | `dwd_loan_apply` | 申请流水 | 5 万 |
| 模型 | `dwd_model_score` | 模型打分 | 5 万 |
| 模型 | `dwd_strategy_decision` | 策略决策 | 5 万 |
| 模型 | `dws_model_monitor_daily` | 模型监控日报 | 2 千 |
| 催收 | `dwd_collection_case` | 催收案件 | 1 万 |
| 催收 | `dwd_collection_action` | 催收动作 | 8 万 |
| 客群 | `dwd_feature_value` | 基础变量取值（长表）| 150 万 |
| 客群 | `dim_customer_tag` | 客群标签 | 4 万 |

#### 30 个核心指标（全部 certified）

**资产质量/风险（12）**：
overdue_rate_m1 / overdue_rate_m3 / overdue_rate_m6 / fpd / spd / vintage_curve / new_loan_amount / new_loan_count / avg_loan_amount / principal_balance / approval_rate / repayment_rate

**催收（6）**：
entry_collection_rate / recovery_rate（含 M1/M2/M3+ 分阶段版本）/ first_recovery_days / contact_effective_rate / promise_fulfillment_rate / delinquency_migration_rate

**模型监控（5）**：
psi / ks / auc / score_bin_bad_rate / score_bin_approval_rate

**变量/客群（4）**：
feature_psi / feature_iv / feature_missing_rate / tag_segment_bad_rate（含 approval / score_distribution 切片）

**通用（3）**：
feature_distribution / strategy_hit_rate / reject_rate

### 5.6 扩展性

| 级别 | 场景 | 改动 | 工作量 |
|---|---|---|---|
| L0 | 现有表加指标 | YAML 加 metric 块 | 10 分钟 |
| L1 | 加新表（现有类型）| YAML 加 datasource+metrics+joins | 1-2 小时 |
| L2 | 加新域 | 新建 YAML 文件 | 半天 |
| L3 | 加新指标类型 | YAML + Jinja 模板 + Composer 注册 | 1-2 天 |
| L4 | 换底层 DB | 实现 Adapter | 1-3 天 |

配套 CLI：`xs-abi schema init <table>`（自动生成骨架）、`xs-abi schema lint`（完整性 + 同义词冲突校验）、`xs-abi benchmark run`（按表过滤跑回归）。

---

## 6. 准确度工程

### 6.1 Golden SQL 库

#### 结构
```yaml
- id: gs_001
  question: ...
  question_variants: [...]
  sql: ...
  dialect: duckdb
  path: A
  metrics_used: [...]
  dimensions_used: [...]
  difficulty: easy|medium|hard|ambiguous|temporal
  domain: ...
  tags: [...]
  status: draft|approved|deprecated
  source: seed|user_feedback|synthetic|migration
  approved_by: ...
  approved_at: ...
  version: 1
  expires_at: null
  notes: ...
```

#### 分层检索（比简单向量 top-k 高 15-20 pp 准确率）
- L1：同 metric + 同难度（权重 1.0）
- L2：同 metric（权重 0.8）
- L3：同 domain + 向量相似 top-10（权重 0.6）
- L4：全库向量 + BM25 top-20（权重 0.3）
- 融合去重后取 top-5 塞 prompt

#### 冷启动（PoC 第一周 50 条）
1. 从 30 个 metric 的 `examples` 转录（30-60 条）
2. 历史 BI SQL 反向写 NL（20-30 条）
3. LLM 合成 + 人工审核（补齐到 50）

**硬性要求**：进入 `approved` 前必须**人工执行过一次 SQL**，否则污染全系统。

#### 运营闭环
```
用户 👍 → candidates(draft) → 每周 review → approved → 重建索引
       👎 → error_case_book → 每周分析 → 修 YAML/prompt/补题
       修正 → correction_log → review → approved
```

指标定义变更时，被影响的 golden SQL 自动标 `expires_at`。

### 6.2 Benchmark 200 题

| 档次 | 题数 | 目的 |
|---|---|---|
| Easy 简单聚合 | 30 | 基础能力 |
| Medium 多表关联 | 50 | Join/粒度/聚合 |
| Hard-Metric 指标口径 | 40 | 语义层命中 |
| Hard-Ambiguous 歧义 | 40 | Clarifier 行为 |
| Hard-Temporal 时间 | 40 | 时间解析 |

**题目结构（JSONL）**：
```json
{
  "id": "q_042",
  "question": "消费贷 M3+ 率按渠道拆分，最近 3 个月",
  "category": "medium",
  "expected": {
    "sql_path": "A",
    "metrics_used": ["overdue_rate_m3"],
    "dimensions_used": ["channel", "stat_date"],
    "result_signature": {
      "columns": ["channel", "month", "overdue_rate_m3"],
      "row_count_range": [12, 30],
      "value_range_per_col": {"overdue_rate_m3": [0.0, 0.1]}
    },
    "should_clarify": false
  },
  "tags": ["ratio", "multi_dim", "temporal_relative"]
}
```

**判对标准**：Execution Accuracy（结果集值匹配，浮点容差 1e-4）优先；Semantic Accuracy（命中 metric/dimension 与 expected 一致）辅助。

**题目来源**：40% 造数据时的已知查询 + 30% LLM 合成 + 20% 历史真题 + 10% 对抗性题目。

### 6.3 评测指标体系

| 指标 | PoC 目标 | 生产目标 |
|---|---|---|
| Execution Accuracy | ≥ 85% | ≥ 95% |
| A 路径命中率 | ≥ 70% | ≥ 85% |
| **A 路径内准确率** | **≥ 98%** | **100%** |
| C 路径准确率 | ≥ 70% | ≥ 85% |
| Clarifier 召回率 | ≥ 80% | ≥ 90% |
| Clarifier 误报率 | ≤ 10% | ≤ 5% |
| Refine 平均轮数 | ≤ 1.2 | ≤ 1.0 |
| P50 / P95 Latency | ≤ 8s / 20s | ≤ 5s / 12s |

**A 路径内准确率是核心承诺**，必须逼近 100%，决定"治理指标"价值是否成立。

### 6.4 CI 回归

```
代码/YAML/prompt 变更 → pre-commit lint
                     → CI: unit tests + benchmark run
                     → evaluation_report.md
                     → regression gate:
                         - A 路径内准确率下降 ≤ 2pp
                         - 总准确率下降 ≤ 5pp
                         - 歧义误报率上升 ≤ 3pp
                       否则阻断合并
```

### 6.5 错题本诊断分类

| 模式 | 根因 | 修复 |
|---|---|---|
| Linker 未命中 | synonyms 不全 | 补 YAML |
| Linker 命中错 | 同义词冲突 | 加 ambiguity_flags |
| SQL 语法错 | LLM 幻觉 / dialect | 补 golden SQL / 换模型 |
| 口径错 | metric 定义模糊 | 改 business_rules |
| 粒度错 | Join 路径或聚合级 | 声明 grain / 主路径 |
| Clarifier 漏 | 歧义规则未登记 | 补 ambiguity_flags |
| Refine 3 轮仍错 | 超出能力 | 人工兜底队列 |

---

## 7. 造数设计

### 7.1 设计原则
**造数不是填表，是把业务规律注入进去。** demo 的说服力完全取决于 vintage 曲线像不像 vintage、PSI 漂移能不能抓到、bad rate 随分段是否单调。

### 7.2 配置参数化

```yaml
# data/seed/config.yml
seed: 42
date_range: [2024-07-01, 2026-04-22]
customer_count: 10000
apply_count: 50000
approval_rate: 0.20

default_hazard:
  base_saturation_mob: 6
  peak_level: 0.004
  score_bin_multipliers: [0.3, 0.6, 1.0, 1.6, 2.5]
  product_multipliers: {CC: 0.9, CL: 1.3, AUTO: 0.6}
  channel_multipliers: {branch: 0.7, app: 1.0, third_party: 1.6}

psi_drift_events:
  - variable: age
    event_date: "2025-09-01"
    drift_type: channel_shift
    magnitude: 0.2
  - variable: income_level
    event_date: "2025-09-01"
    magnitude: 0.15

model_decay:
  - model: model_v2
    start_date: "2026-01-01"
    ks_start: 0.38
    ks_end: 0.28
    duration_days: 90

collection_transition:
  m1_to_m2: 0.30
  m2_to_m3: 0.40
  recovery_rate: {M1: 0.70, M2: 0.45, M3: 0.18}

temporal_patterns:
  q4_apply_boost: 1.15
  spring_festival_pre_boost: 1.30
  weekend_apply_drop: 0.60
```

### 7.3 8 步生成流程

1. 客户画像 + 标签（`dim_customer`, `dim_customer_tag`）
2. 产品/渠道/区域字典（`dim_product`）
3. 申请流（`dwd_loan_apply`）——含时间规律
4. 模型打分（`dwd_model_score`）——与未来违约相关
5. 策略决策 + 基础变量（`dwd_strategy_decision`, `dwd_feature_value`）——注入 PSI 漂移
6. 放款 + 快照 + 还款（`dws_loan_daily_snapshot`, `dwd_repayment_record`）——vintage hazard 模型
7. 催收（`dwd_collection_case`, `dwd_collection_action`）——迁徙 + 催回率
8. 模型监控日报（`dws_model_monitor_daily`）——聚合 + 衰减

### 7.4 关键"故事点"

| 故事 | 实现 |
|---|---|
| Vintage 对数爬坡 | `default_hazard(mob)` = `base * (1 - exp(-mob/6))` |
| PSI 漂移可被发现 | 2025-09 新渠道，age 变量 PSI 从 0.04 → 0.21 |
| 模型衰减 | 2026-01 起 model_v2 KS 从 0.38 线性下滑到 0.28 |
| 客群分层 bad rate | 5 档分数段 bad rate 0.8% / 1.5% / 2.8% / 5.2% / 9.8% |
| 催收迁徙 | M1→M2 30%, M2→M3+ 40%, 催回 70/45/18% |
| 时间季节性 | Q4 申请 +15%，春节前 +30%，周末 -40% |

### 7.5 Ground Truth Manifest

生成完输出标准答案清单，benchmark 自动对照：

```yaml
data_version: 1.0.0
seed: 42
generated_at: "2026-04-22T10:00:00"
known_values:
  - metric: overdue_rate_m3
    filters: {product_type: CL, stat_date: 2026-03-31}
    expected_value: 0.0283
    tolerance: 0.001
  - metric: feature_psi
    filters: {feature_name: age, compare_period: 2025-10, base_period: 2025-08}
    expected_value: 0.21
    tolerance: 0.02
  - metric: vintage_curve
    filters: {product_type: CL, disbursement_month: 2024-10}
    expected_mob_12_rate: 0.035
    tolerance: 0.005
```

### 7.6 验收

造完立即跑 20 个代表性查询**肉眼 + 数值双重验收**（M3+ 趋势 / vintage / PSI / KS 衰减 / 分数段 bad rate / 渠道×产品 / 迁徙 / 季节性 / 客群对比 等）。任一"看起来不像业务数据"，回去调 config.yml 重跑。

### 7.7 工作量

约 **4.5 天**：基础生成（0.5d）+ 贷款生命周期 vintage hazard（1d）+ PSI/模型衰减注入（0.5d）+ 催收（0.5d）+ 监控聚合（0.5d）+ Manifest（0.5d）+ 20 题验收调参（1d）。

---

## 8. 沙箱与安全

### 8.1 PoC 实施层次

| 层级 | 实施 |
|---|---|
| **L1 SQL 白名单** | sqlglot AST，仅 SELECT，禁 DDL/DML/系统函数 |
| **L2 资源限制** | 超时 30s；结果行上限 10 万；自动注入 LIMIT；EXPLAIN 干跑估算 |
| **L3 表/列白名单** | 白名单从语义层 YAML 派生；敏感字段（`pii: true`）默认屏蔽 |
| **L5 审计日志** | SQLite 记录：时间、用户、原问题、SQL、路径 A/C、命中 metric、耗时、行数、成功与否、👍👎 反馈 |

### 8.2 延后（留钩子）

| 层级 | 钩子位置 |
|---|---|
| L4 账号隔离 | Adapter 层；PoC 用 DuckDB `read_only=true`，生产切 Hive 只读角色 |
| L6 PII 脱敏 | 语义层 `pii: true` 标记已预留；后期加脱敏规则 |
| L7 Docker 隔离 | 架构支持容器化，生产前再打 |
| L8 Prompt 注入防护 | 规则 + LLM 判别器，生产前加 |

---

## 9. 开发里程碑（PoC）

| 周 | 里程碑 |
|---|---|
| W1 | 环境 + DuckDB + 造数脚本 + 20 题验收 + 语义层 YAML 骨架（3-4 个 metric）|
| W2 | Agent 骨架（9 个 + LangGraph）+ A 路径打通（simple/ratio 两类）+ NiceGUI 基础页面 |
| W3 | 完整语义层（30 个 metric + 3 种复杂类型 Jinja 模板）+ Entity/Value Linker + 向量库 + 术语库 |
| W4 | C 路径 + Validator 4 层 + Refiner 循环 + Executor 沙箱 + 审计日志 |
| W5 | Viz Picker（规则 + LLM 兜底）+ Agent 轨迹 UI + 反馈闭环 + Golden SQL 50 条 |
| W6 | Benchmark 200 题 + 评测脚本 + 调 prompt/synonyms 到目标准确率 + 最终 demo |

**关键验收项**（缺一不可）：
- [ ] 20 题代表性查询肉眼 + 数值验收通过
- [ ] Benchmark 200 题总准确率 ≥ 85%
- [ ] A 路径内准确率 ≥ 98%
- [ ] Clarifier 歧义召回率 ≥ 80%
- [ ] 沙箱四层（L1+L2+L3+L5）全部通过渗透测试（包括尝试 DROP、跨库访问、超时）
- [ ] UI demo 能顺畅展示 10 个业务场景

---

## 10. 风险与未决事项

### 10.1 主要风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| LLM API 访问受限 | PoC 无法跑 | OpenAI 兼容协议 + 多厂商备份（DeepSeek/Kimi/Claude/本地 vLLM）|
| Golden SQL 审核不及时 | 准确率停滞 | 冷启动 50 条种子；每周固定 review 节奏 |
| 复杂指标（vintage/PSI）Jinja 模板 bug | A 路径内准确率掉档 | 模板单测覆盖；Ground Truth Manifest 数值校验 |
| 同义词冲突 | Linker 命中错指标 | lint 工具全局唯一性校验；ambiguity_flags 兜底 |
| DuckDB 与 Hive 方言差异 | 生产切换不平滑 | sqlglot transpile 测试覆盖主要 pattern；adapter 单测 |
| 业务口径变更 | 历史 Golden SQL/Benchmark 失效 | version 字段 + expires_at + CI 回归告警 |

### 10.2 未决事项（实施前再定）

- LLM 具体厂商选择（依据公司访问能力）
- Embedding 模型是否本地部署（依据对外网的态度）
- 审计日志保留周期（合规要求待确认）
- Clarifier 反问次数上限（单轮会话最多反问几次）

---

## 11. 附录：借鉴项目对照

| 借鉴点 | 来源 |
|---|---|
| 语义层骨架（metric/dim/entity/join/rules）| WrenAI MDL |
| 多 agent 编排 + Schema Mapper | SuperSonic |
| Golden SQL + instructions 热补丁 | Dataherald |
| Refiner 执行反馈循环 | MAC-SQL |
| Critic / Unit Tester（架构预留）| CHESS |
| 中文术语库 + SQL 示例 YAML | SQLBot |
| 图表类型自动推断 | SQLBot + ECharts |
| 三类训练数据（DDL/文档/示例）冷启动 | Vanna AI |
| LLM 适配层（OpenAI 兼容协议）| 通用 + SQLBot model_factory 思路 |
| sqlglot 方言 transpile | 通用实践 |
| 分层 few-shot 检索 | Dataherald + 自研 |
| Schema 裁剪 | MAC-SQL Selector + CHESS Schema Selector |

---

## 12. 决策摘要（便于快速 review）

| 编号 | 决策 | 选项 | 理由 |
|---|---|---|---|
| D-01 | 范围 | 纯本地 PoC | 架构可迁移，但聚焦验证 |
| D-02 | LLM 接入 | 混合（公网 API，预留本地）| OpenAI 兼容协议统一 |
| D-03 | 业务域 | 资产质量+风险 + 模型策略（+ 催收 + 客群）| 指标歧义最集中的域 |
| D-04 | 语义层策略 | A 为主 + C 为辅 | A 保 100% 准确，C 留灵活 |
| D-05 | Agent 数 | 9 + Orchestrator | 职责单一可独立测试 |
| D-06 | Critic | 架构预留，PoC 不做 | 成本考虑 |
| D-07 | UI | NiceGUI | 传统 BI 风 + Python 单栈 |
| D-08 | 沙箱层次 | L1+L2+L3+L5 | 其余留钩子 |
| D-09 | A 路径 SQL | 纯模板，不过 LLM | 100% 准确的基石 |
| D-10 | 复杂指标 | Jinja 模板 + type 分派 | vintage/PSI/迁徙不靠 LLM |
| D-11 | 评测 | Benchmark 200 题 + A 路径硬承诺 | 准确率可度量 |
| D-12 | 借鉴策略 | 博采众长（不 fork 单项目）| 每个项目有自己的坑 |

---

*—— 设计稿 END ——*
