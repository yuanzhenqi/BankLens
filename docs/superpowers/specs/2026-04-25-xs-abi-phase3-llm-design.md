# XS_ABI Phase 3 设计稿 · 真实 LLM + LangGraph 编排（B 标准版）

- **版本**：1.0
- **日期**：2026-04-25
- **范围**：把 Phase 2 的 mock 后端替换为真实 LLM 驱动的 4 agent + LangGraph
- **依据**：主设计稿 `2026-04-22-xs-abi-nl2sql-design.md`（§3-4 Agent 层架构）+ 前端设计稿 `2026-04-25-xs-abi-frontend-design.md`（§10 后端契约）
- **预算**：5-7 天

---

## 0. 摘要（TL;DR）

把 Phase 2 的 mock 后端（regex pattern + canned trace）替换为真实 LLM 驱动的 4 agent 编排：

1. **范围 B 标准版**：Planner / Entity Linker / SQL Composer (A 模板 / C LLM) / Viz Picker 共 4 agent 上 LLM；Validator / Refiner / Clarifier / Critic 留 Phase 4
2. **LLM 接入**：OpenAI 兼容协议 + env 配置（DeepSeek / Kimi / OpenAI / 内部网关皆可，零代码切换）
3. **Embedding**：bge-m3 本地（中文 SOTA，离线，1.3GB）+ ChromaDB 向量库
4. **编排**：LangGraph state machine + `astream_events` 流式
5. **A 路径**：YAML 模板组装，**不过 LLM**，保 100% 准确（继承 Phase 1 metric_sql.py）
6. **C 路径**：LLM 自由生成 + hardcoded few-shot；前端打"未治理"警告
7. **测试**：默认 mock + `@pytest.mark.llm_real` 集成 + vcr 录像重放
8. **前端契约不变**：StateUpdate / QueryResult / AgentStep 数据契约保持，前端零改动

完成后用户可以**自由用中文问超出 Phase 2 模板的问题**，A 路径治理指标可信，C 路径未治理问题可用但有警示。

---

## 1. 范围与目标

### 1.1 完成 Phase 3 后的能力差异

| 能力 | Phase 2（当前） | Phase 3 (B) |
|---|---|---|
| 自由问句解析 | ❌ 仅 3 个写死 regex | ✅ LLM 真解意图 |
| 时间表达 | ❌ "今年三月" 不识别 | ✅ LLM 转 `BETWEEN ...` |
| 维度拆分 | ❌ "按渠道" 忽略 | ✅ Planner 输出 dimensions |
| 同义词识别 | ❌ 限 hardcoded synonyms | ✅ embedding 召回 + LLM 重排 |
| C 路径 SQL | ❌ 永远返 `SELECT COUNT(*)` | ✅ LLM 真生成 |
| Agent 轨迹 | ❌ 写死耗时 | ✅ 真实耗时 + 真 prompt + 真输出 |
| 前端 | ✅ 已可用，零改动 | ✅ 同上 |

### 1.2 Phase 3 (B) 范围

**做的 4 个真 LLM agent**：

| Agent | LLM 角色 | 输入 | 输出 |
|---|---|---|---|
| **Planner** | 全 LLM | 用户原文 query | 结构化 JSON `ParsedIntent` |
| **Entity Linker** | embedding + LLM 重排 | parsed_intent + ChromaDB 候选 | `LinkedMetric` 列表 + path A/C 分流 |
| **SQL Composer** | A 路径无 LLM / C 路径调 LLM | linked entities + (C 路径) few-shot | SQL 字符串 + path 标记 |
| **Viz Picker** | 规则优先 + LLM 兜底 | 结果 columns/rows | chart_type + ECharts option |

### 1.3 Phase 3 (B) **不做**的（留 Phase 4 增量）

- **Validator**（sqlglot AST + EXPLAIN 4 层校验）
- **Refiner**（3 轮 retry 循环）
- **Critic**（高风险二次校验）
- **Clarifier**（歧义反问；命中失败直接走 C 路径不反问）
- **Value Linker**（拆独立 agent；简化合并到 Composer prompt）
- **Golden SQL 库**（C 路径 few-shot 用 hardcoded 示例）
- **Benchmark 评测集**（手动 UAT 验收 10 题）

### 1.4 验收标准

| 项 | 目标 |
|---|---|
| 自由问句解析 | 测试 10 个不在 Phase 2 模板的中文问题，A 路径命中率 ≥ 70% |
| A 路径 SQL 准确率 | 4 个治理指标范围内，10 个 A 路径问题对应 SQL 100% 正确 |
| C 路径基本可用 | LLM 生成的 SQL 简化版校验（sqlglot 语法 parse）通过率 ≥ 90% |
| 端到端响应时间 | P50 ≤ 5s，P95 ≤ 12s（DeepSeek API 实测） |
| 前端契约 | NiceGUI 显示真实 7 步 agent 进度，零改动复用 Phase 2 UI |
| 测试 | pytest 全绿（mock LLM）+ 5 个 vcr 集成 |
| 工作量 | 5-7 天 |

---

## 2. LLM 客户端架构

### 2.1 抽象层

```python
# xs_abi/llm/base.py
class LLMClient(Protocol):
    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        """以 JSON mode 返回结构化 Pydantic 对象."""
        ...
    
    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        """返回自由文本（少量场景：viz picker 兜底）."""
        ...


def get_llm_client() -> LLMClient:
    """单例 factory，从 env 决定实例."""
    ...
```

### 2.2 OpenAI 兼容实现

`xs_abi/llm/openai_compat.py`：
- 用 `openai>=1.0` 官方 SDK（DeepSeek / Kimi / OpenAI / 内部网关都兼容）
- JSON mode：`response_format={"type": "json_object"}` 强制 JSON
- Schema 验证：`schema.model_validate_json(content)`，失败时把错误回灌 prompt 重试 1 次
- 默认参数：`temperature=0` for JSON tasks（确定性）/ `temperature=0.7` for text

### 2.3 Embedding（bge-m3 本地）

`xs_abi/llm/embedding.py`：
- `sentence_transformers.SentenceTransformer("BAAI/bge-m3")`
- 单例（避免重复加载）
- 默认 `cpu`，env `EMBEDDING_DEVICE=mps` 启用 Apple Silicon GPU
- 首次启动自动下载到 `~/.cache/huggingface`（README 标注，~1.3GB）

### 2.4 Mock client

`xs_abi/llm/mock.py`：
- `MockLLMClient(responses: list[BaseModel | str])`：按顺序返回预设响应
- 测试用 monkeypatch 替换 `get_llm_client`
- vcr 集成：录真 API 响应到 `tests/cassettes/*.yaml`，CI 重放

### 2.5 配置（.env.example 补充）

```bash
# LLM 配置（OpenAI 兼容协议）
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxx
LLM_MODEL=deepseek-chat
LLM_TIMEOUT=30
LLM_MAX_RETRIES=2

# Embedding（本地 bge-m3）
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu
```

---

## 3. LangGraph 状态机

### 3.1 共享状态对象

```python
# xs_abi/agents/state.py
from pydantic import BaseModel, Field
from typing import Literal


class ParsedIntent(BaseModel):
    metrics: list[str]
    dimensions: list[str] = []
    filters: dict[str, str] = {}
    time_range: dict[str, str] | None = None
    granularity: Literal["day", "month", "quarter"] | None = None


class LinkedMetric(BaseModel):
    name: str
    confidence: float
    matched_synonym: str
    reason: str


class AgentStep(BaseModel):
    """与 Phase 2 contract 一致, 不重新定义."""
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = Field(default_factory=dict)


class QueryState(BaseModel):
    user_query: str
    parsed_intent: ParsedIntent | None = None
    linked_metrics: list[LinkedMetric] = []
    sql_path: Literal["A", "C"] | None = None
    generated_sql: str | None = None
    composer_rationale: str | None = None
    columns: list[str] = []
    rows: list[list] = []
    execution_error: str | None = None
    chart_type: str | None = None
    chart_option: dict | None = None
    agent_trace: list[AgentStep] = []
    refine_count: int = 0  # Phase 4 用，B 阶段恒 0
```

### 3.2 拓扑（B 简化版）

```
              ┌──────────────────────────────────────────────┐
              │                                              │
START → Planner → EntityLinker ─?─→ Composer(A) → Executor → VizPicker → END
                       │                                ↑
                       └─?─→ Composer(C, LLM) ──────────┘

Edge logic:
  EntityLinker.confidence ≥ 0.7  →  Composer A 路径
  EntityLinker.confidence < 0.7  →  Composer C 路径
  
  Executor 失败 → state.execution_error 写入，跳过 VizPicker 直接 END
```

简化要点：
- **没有 Clarifier**（命中失败直走 C 路径）
- **没有 Validator/Refiner**（Composer 输出直接给 Executor）
- Composer 内部 if/else：A 路径无 LLM；C 路径调 LLM
- Phase 4 在 Composer 后插 Validator 节点 + Refiner retry edges 即可，**B 阶段代码不返工**

### 3.3 流式 events（前端契约）

LangGraph `astream_events()` 转换成前端契约的 StateUpdate：

```python
# xs_abi/agents/orchestrator.py
async def run_graph(query: str, db_path: Path) -> AsyncIterator[StateUpdate]:
    state = QueryState(user_query=query)
    async for event in graph.astream_events(state, version="v2"):
        if event["event"] == "on_chain_start":
            yield StateUpdate(kind="agent_started", agent=event["name"])
        elif event["event"] == "on_chain_end":
            agent_step = event["data"]["output"].agent_trace[-1]
            yield StateUpdate(kind="agent_completed", agent=event["name"],
                              payload=agent_step)
    yield StateUpdate(kind="final_result", payload=_to_query_result(final_state))
```

**前端契约**（StateUpdate / QueryResult / AgentStep 字段）**完全不变**，`xs_abi/app/api.py::run_query` 内部从 mock 切到 orchestrator 调用，前端零改动。

---

## 4. 4 个 Agent 详细规格

### 4.1 Planner

**职责**：用户中文问题 → 结构化意图 JSON。

**Prompt**（`prompts/planner.j2`）：

```
你是银行消金 BI 系统的意图解析助手。把用户的中文问题解析成结构化 JSON。

可用的 metric（仅供识别意图，不必完全匹配）：
- M3+ 逾期率 (overdue_rate_m3) - 同义: M3+, 90+逾期率, 不良率
- 新增放款金额 (new_loan_amount) - 同义: 放款额, 新发放贷款
- 在贷余额 (principal_balance) - 同义: 余额, 本金余额
- 审批通过率 (approval_rate) - 同义: 通过率, 过件率

可用维度：product_type / channel / region / stat_date / apply_date

输出 JSON：
- metrics: list[str]   # 用户问的指标 label
- dimensions: list[str] # 拆分维度
- filters: dict        # 过滤条件
- time_range: {start, end} | null
- granularity: "day" | "month" | "quarter" | null

用户问题: {{user_query}}
```

**输出**：`ParsedIntent`（见 §3.1）

**失败兜底**：JSON 解析 retry 1 次（带错误信息）；仍失败 → `execution_error="无法解析意图"`，前端显示错误。

### 4.2 Entity Linker

**两阶段召回**：

1. **embedding 召回**（无 LLM）：启动时把所有 metric/dim 的 `name + label + synonyms` embed 进 ChromaDB；query 中的 metric 词逐个 embed → top-5 召回 candidates。
2. **LLM 重排**：把 top-5 candidates + 用户原始问题 give LLM；LLM 选出最匹配 + 置信度 0.0-1.0；阈值 ≥ 0.7 → A 路径，否则 → C 路径。

**Prompt**（`prompts/entity_linker.j2`）：

```
用户问的指标 "{{user_term}}" 最匹配以下哪个？

候选:
{{ candidates_json }}

返回 JSON: {"selected": "<id> | null", "confidence": 0.0-1.0, "reason": "<short>"}
```

**输出**：`LinkedMetric`（见 §3.1）

### 4.3 SQL Composer

**A 路径（不调 LLM）**：
- 从 `xs_abi.data.metric_sql.METRIC_SQL` 复用 Phase 1 的 SQL 模板
- 用 Planner 解的 filters / time_range 渲染 SQL
- 直接返 SQL + path="A"

**C 路径（调 LLM）**：
- prompt 注入 schema（4 张相关表的 DDL）+ 用户问题 + parsed_intent + 1-2 个 hardcoded few-shot 示例
- LLM 返 `{sql: str, rationale: str}`
- 用 Pydantic schema 限制返回格式
- **不做** Validator 校验（Phase 4 接），直接给 Executor

**Prompt（C 路径）**（`prompts/sql_composer_c.j2`）：

```
你是银行消金 BI 的 SQL 生成器。基于以下 schema 和用户问题生成 DuckDB SQL。

可用表：
{{ schema_ddl }}

用户问题: {{ user_query }}
解析意图: {{ parsed_intent_json }}

约束：
- 只允许 SELECT，不能 DROP / INSERT / UPDATE
- 用 DuckDB 方言（strftime / DATE_TRUNC 等）
- 排除核销贷款：loan_status IN ('NORMAL', 'OVERDUE')
- 时间用 stat_date

示例:
{{ few_shot_examples }}

返回 JSON: {"sql": "...", "rationale": "..."}
```

### 4.4 Viz Picker

**规则优先**（覆盖 90% 场景，无 LLM）：
- 1 行 1 列数值 → KPI
- 时间列 + 数值列 → line
- 分类列 + 数值列 ≤10 → bar
- 否则 → table 兜底

**LLM 兜底**（仅当规则匹配不到合适图表）：
- 给 LLM 看 columns + 前 5 行 + 用户原意
- LLM 推荐 chart_type，Pydantic 限制返回值在 `{kpi, line, bar, table}` 之间

---

## 5. 向量库 + 语义层加载

### 5.1 ChromaDB 集成

```python
# xs_abi/llm/vector_store.py
class VectorStore:
    def __init__(self, persist_dir: Path = Path("data/chroma")):
        self.client = chromadb.PersistentClient(path=str(persist_dir))
        self.metric_coll = self.client.get_or_create_collection("metrics")
        self.dim_coll = self.client.get_or_create_collection("dimensions")
    
    def index_semantic_layer(self, layer: SemanticLayer) -> None:
        """启动时把 metric/dim 的 synonyms embed 进库."""
        ...
    
    def search_metric(self, query: str, top_k: int = 5) -> list[MetricCandidate]:
        ...
```

### 5.2 启动流程

`xs-abi web` 启动时：
1. 加载 `semantic/models/*.yml` → SemanticLayer
2. `vector_store.index_semantic_layer(layer)` 重建 metric/dim 索引（500ms 内，4 metric + 4 dim）
3. 重建避免 YAML 改后忘记同步

### 5.3 数据存放

```
data/
├── chroma/                    # NEW: ChromaDB 持久化
│   └── chroma.sqlite3
└── ground_truth/manifest.yml  # 已存在
```

`.gitignore` 加 `data/chroma/`。

---

## 6. Prompt 管理 + 文件结构

### 6.1 Prompt 文件

```
xs_abi/agents/prompts/
├── _system_base.j2             # 共用 system prompt（角色定义）
├── planner.j2                  # 意图解析
├── entity_linker.j2            # 实体重排
├── sql_composer_c.j2           # C 路径 SQL 生成
└── viz_picker.j2               # 图表选型兜底
```

Jinja2 渲染，变量从 QueryState 注入。**Prompt 独立文件**方便 prompt engineering 调试（不动代码）。

### 6.2 完整新增/修改文件结构

```
xs_abi/
├── llm/                            # NEW
│   ├── __init__.py
│   ├── base.py                     # LLMClient Protocol + factory
│   ├── openai_compat.py            # OpenAI SDK 包装
│   ├── embedding.py                # bge-m3 包装
│   ├── vector_store.py             # ChromaDB 包装
│   └── mock.py                     # 测试 mock
├── agents/                         # NEW
│   ├── __init__.py
│   ├── state.py                    # QueryState
│   ├── planner.py
│   ├── entity_linker.py
│   ├── sql_composer.py             # A 模板 + C LLM 双路径
│   ├── viz_picker.py
│   ├── orchestrator.py             # LangGraph 编排
│   └── prompts/
│       └── *.j2
├── data/
│   └── metric_sql.py               # （已存在 Phase 1）— Composer A 路径直接复用
└── app/
    └── api.py                      # MODIFY: run_query 内部从 mock 改调 orchestrator

tests/
├── test_llm_base.py                # NEW: mock client + retry
├── test_llm_embedding.py           # NEW: bge-m3 加载（@pytest.mark.slow）
├── test_llm_vector_store.py        # NEW: ChromaDB 索引
├── test_agent_planner.py           # NEW: mock LLM
├── test_agent_entity_linker.py     # NEW
├── test_agent_sql_composer.py      # NEW: A 模板 + C 路径 mock LLM
├── test_agent_viz_picker.py        # NEW
├── test_agent_orchestrator.py      # NEW: 完整 graph mock
└── cassettes/                      # NEW: vcr 录像
    └── *.yaml
```

---

## 7. 迁移 Phase 2 mock + 测试策略

### 7.1 迁移做法

```python
# xs_abi/app/api.py 修改 run_query 内部
async def run_query(query: str, db_path: Path = ...) -> AsyncIterator[StateUpdate]:
    from xs_abi.agents.orchestrator import run_graph
    async for update in run_graph(query, db_path):
        yield update
```

`StateUpdate` / `QueryResult` / `AgentStep` 契约不变 → **前端零改动**。

Phase 2 的 `_PATTERNS` regex 模式表删除（regex 简化版历史归档保留）。

### 7.2 测试金字塔

**Level 1：单元测试（120+，全 mock，秒级）**
- LLMClient mock retry / JSON parse fail
- 每个 agent 用 MockLLMClient + 预设响应跑
- A 路径模板组装：现有 `test_data_metric_sql.py` 已覆盖

**Level 2：集成测试（5-10，vcr 录像，秒级 CI / 真调用 ~¥0.05/次）**
- 完整 LangGraph 跑通（mock LLM 重放 cassettes）
- 4 个治理指标各 1 个 + 3-5 个 C 路径
- 标记 `@pytest.mark.integration`

**Level 3：E2E（5，真 LLM，手动）**
- 启动 NiceGUI + 真 LLM，验证 UI 真实 agent 进度
- 标记 `@pytest.mark.llm_real`，CI 默认跳过

### 7.3 手动 UAT（10 测试问题）

**A 路径（应命中治理）**：
1. "看一下今年三月份消费贷的不良率"
2. "渠道级 M3+ 趋势"
3. "在贷余额按产品类型拆"
4. "上个月审批通过率"
5. "Q1 消费贷新增放款金额"
6. "信用卡 M3+"

**C 路径（应走自由生成）**：
7. "上周二 vs 上周一审批通过率差多少"
8. "AUTO 客户里 30 岁以下的占比"

**应失败**：
9. "客户老王的贷款情况"（PII，无法映射）
10. "今天天气如何"（完全无关）

---

## 8. 风险与未决事项

### 8.1 主要风险

| 风险 | 缓解 |
|---|---|
| LLM 输出 JSON 格式坏 | Pydantic `model_validate_json` retry 1 次 + 错误信息回灌；2 次失败 → `execution_error` |
| LLM 网络延迟（10s+）| `LLM_TIMEOUT=30` 默认，超时记 error；前端 loading 状态正常显示 |
| Confidence 阈值估准不准 | Phase 3 完成后人工 review 10 个 UAT 问题，必要时调阈值或加 synonyms |
| C 路径 LLM 生成危险 SQL | 简化 sqlglot.parse 校验：失败拒绝；Phase 4 加完整 4 层 |
| bge-m3 首次下载（1.3GB）网络慢 | README 标注 + 提供离线下载说明 |
| LangGraph stream 在 NiceGUI 是否流畅 | Phase 2 已用 NiceGUI clear+rebuild 模式跑通，Phase 3 复用 |
| LLM API 限流 / 服务不可用 | env 切别家厂商即可，零代码改动 |

### 8.2 未决事项

- 公司具体能调哪些 LLM API？API key 配置到哪里？
- bge-m3 模型路径锁项目目录还是 `~/.cache/huggingface`？
- Phase 3 完成后是否扩 metric 到 12-15 再做 Phase 4？还是 4 个跑下去先验证 Validator 价值？

---

## 9. 决策摘要

| 编号 | 决策 | 选项 | 理由 |
|---|---|---|---|
| P3-01 | 范围 | B 标准版（4 agent + LangGraph + ChromaDB）| 核心增量价值 + 5-7 天可控 |
| P3-02 | LLM 接入 | OpenAI 兼容协议 + env 配置 | 厂商无关，切换零代码 |
| P3-03 | Embedding | bge-m3 本地 | 不出网 + 中文 SOTA + 离线 |
| P3-04 | 编排 | LangGraph + astream_events | 设计稿 D-05 锁定 |
| P3-05 | Validator/Refiner/Critic | 不做（Phase 4）| 没 benchmark 调不准 |
| P3-06 | Clarifier | 不做（命中失败直走 C 路径）| Phase 4 接 |
| P3-07 | Value Linker | 合并到 Composer prompt | 简化 |
| P3-08 | Composer A 路径 | 不调 LLM（YAML 模板）| 100% 准确 |
| P3-09 | Composer C 路径 | LLM + hardcoded few-shot | Golden SQL 库 Phase 4 接 |
| P3-10 | Viz Picker | 规则优先，LLM 兜底 | 90% 场景规则够用 |
| P3-11 | Confidence 阈值 | 0.7（Entity Linker 走 A/C 分流）| 默认值，PoC 后 review |
| P3-12 | Prompt 文件 | Jinja2 模板独立文件 | 调试方便 |
| P3-13 | 测试 | 默认 mock + `@pytest.mark.llm_real` + vcr 重放 | CI 零成本 |
| P3-14 | 流式 SQL | 不做 | Composer 一次性返 |
| P3-15 | metric 数量 | 维持 4 个 | 先验证链路 |
| P3-16 | 前端契约 | 不变 | 零改动 |

---

## 10. 开发里程碑（5-7 天）

| 天 | 内容 | 验收 |
|---|---|---|
| Day 1 | LLM 客户端层（base/openai_compat/embedding/vector_store/mock）+ env 配置 + 单测 | LLM mock 测试 ≥ 10 个全绿 |
| Day 2 | Planner agent + prompt + 单测 | 5 个测试问题解析 JSON 100% 通过 |
| Day 3 | Entity Linker + ChromaDB 索引 + 单测 | 4 metric 命中率 100% |
| Day 4 | SQL Composer A + C（含 hardcoded few-shot）| A 4 个治理指标完整生成 + C LLM 跑通 |
| Day 5 | Viz Picker + Orchestrator LangGraph 拼装 | end-to-end 跑通 5 个测试问题 |
| Day 6 | NiceGUI 集成（替换 mock）+ vcr 录像 5 个 | 浏览器真跑：用户输入 → 真 LLM → 真 trace |
| Day 7 | UAT + bug 修 + README 更新 | 10 测试问题 ≥ 7 个 A 路径通过 |

---

## 11. 与 Phase 4 的边界

明确 Phase 4 增量任务（Phase 3 不做）：

- **Validator**（4 层校验：sqlglot AST + schema 验证 + 指纹比对 + EXPLAIN 干跑）
- **Refiner**（拿 Validator 错误重写 SQL，3 轮 retry 循环）
- **Clarifier 反问**（前端歧义反问 UI + agent 实现）
- **Value Linker**（拆出独立 agent，"M3+" → `overdue_days≥90` 这类值映射）
- **Golden SQL 库**（替换 Phase 3 hardcoded few-shot；分层检索）
- **Critic agent**（高风险问题二次校验）
- **语义层扩**：4 → 12-15 metric
- **Benchmark**：30 题评测集 + 评测脚本

---

*—— Phase 3 设计稿 END ——*
