# XS_ABI Phase 4b 设计稿 · C 路径 Validator + Refiner + 前端错误 UX

- **版本**：1.0
- **日期**：2026-04-26
- **范围**：给 LLM 自由生成的 C 路径加 SQL 沙箱校验闸门 + 单轮重写 retry + 前端失败态可见
- **依据**：Phase 3 设计稿 §11 / Phase 4a UAT 复盘 / 2026-04-26 code review (P0-3 + P1-4)
- **预算**：3-4 天

---

## 0. 摘要（TL;DR）

Phase 4a 给 A 路径加了维度扩展，但 LLM 自由生成的 **C 路径 SQL 仍直接进 DuckDB 执行**——没有任何沙箱校验。这是 code review 标记为 **P0-3** 的安全风险。同时 Phase 2 起前端有个未实现的 `# Phase 3 加 failure_state 字段` 占位（P1-4）：LLM 超时或 SQL 报错后用户看到空态而不是错误信息。

Phase 4b 一并解决：

1. **Validator agent**：5 项 SQL 沙箱校验（仅 C 路径），用 sqlglot 做 AST 校验 + EXPLAIN dry-run
2. **Refiner agent**：Validator 失败时单轮 LLM 重写（拿错误反馈），再失败终止
3. **前端 error UX**：`AppState.error_message` + `failure_card` 组件，主区显示故障点

完成后 C 路径产出的 SQL 必须过沙箱才能执行；用户能看到失败原因。

---

## 1. 范围与目标

### 1.1 Phase 4a vs Phase 4b 能力差异

| 能力 | Phase 4a | Phase 4b |
|---|---|---|
| C 路径 LLM SQL 直接执行 | ✗ 危险（DROP/外部读文件/多语句都可能跑）| ✅ 必经 Validator |
| 单轮 retry 修 LLM bug | ✗ 一次失败就报错 | ✅ Refiner 拿错误反馈重写一次 |
| LLM 超时/SQL 报错前端显示 | ✗ 静默回空态 | ✅ failure card 显示错误 + 故障点 |
| Auto-LIMIT 防扫表 | ✗ 没限制 | ✅ 缺则注入 LIMIT 10000 |
| A 路径 | ✓ 完整（不变）| ✓ 不变（不过 Validator） |

### 1.2 范围（B 标准版，参考 Phase 3 spec §11）

- ✅ Validator agent — 5 项校验：
  1. sqlglot 解析必须恰好 1 条语句
  2. 顶层必须是 SELECT
  3. FROM/JOIN 表名 ⊂ 4 张表白名单
  4. 禁外部访问函数（read_csv / read_parquet / httpfs / glob 等）
  5. EXPLAIN dry-run 必须无错（read-only 连接）
  + Auto-LIMIT 10000 注入（缺则加，有则不动）
- ✅ Refiner agent — 单轮 LLM 重写
- ✅ Orchestrator 拓扑改：C 路径 Composer → Validator → ok? Executor / fail? Refiner → Validator → ok? Executor / 仍 fail? END(error)
- ✅ `xs_abi/app/state.py` 加 `error_message` 字段；`xs_abi/app/components/failure_card.py` 新组件

### 1.3 不做（推到 4c+）

- ❌ Golden SQL 库分层检索 + 指纹比对（4c）
- ❌ schema 字段独立校验（EXPLAIN 已捕获 column unknown）
- ❌ A 路径过 Validator（信任 per-metric composer）
- ❌ ≥ 2 轮 retry（实证收益递减；qwen-plus 单次 60s，多 retry 会让超时严重）
- ❌ Critic agent / Clarifier 反问（4d）
- ❌ Phase 3 spec 提到的"指纹比对"层（依赖 Golden SQL，留 4c）

### 1.4 验收

| 项 | 目标 |
|---|---|
| `pytest -v` | 全绿（253 现有 + ~26 新 ≈ 279）|
| `pytest -m llm_real` | 5 cassette 仍全绿（C 路径走 Validator 但 SQL 应能过）|
| 危险 SQL 测试 | 注入 `DROP TABLE x` / `read_csv('/tmp/x')` / 多语句 等 → Validator 拒；前端显示 failure card |
| Refiner 触发场景 | LLM 写错列名 → Validator EXPLAIN 失败 → Refiner 修 → 通过 |
| 前端可见性 | LLM 超时 / Validator 拒 / Refiner 用尽：主区显示 ⚠ 卡 + 错误原因 + 故障 agent 名 |
| 工作量 | 3-4 天 |

---

## 2. Validator agent

### 2.1 接口

`xs_abi/agents/validator.py`：

```python
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    sql: str            # 通过则可能是 auto-LIMIT 改写后的 SQL
    error: str | None   # 失败原因（人话，给 Refiner / 前端）
    error_kind: Literal[
        "multi_statement", "non_select", "table_blacklist",
        "external_fn", "explain_fail",
    ] | None


def validate(sql: str, db_path: Path) -> ValidationResult:
    """C 路径生成的 SQL 安全闸门 — 5 检查 + auto-LIMIT 注入."""
```

### 2.2 实现逻辑

```python
import re
import sqlglot
from sqlglot import expressions as exp

_TABLE_WHITELIST = frozenset({
    "dws_loan_daily_snapshot",
    "dwd_loan_apply",
    "dws_model_monitor_daily",
    "dwd_collection_case",
})

_EXTERNAL_FN_RE = re.compile(
    r"\b(read_csv|read_parquet|read_json|read_csv_auto|"
    r"glob|httpfs|duckdb_extensions|pragma|copy)\s*\(",
    re.IGNORECASE,
)


def validate(sql: str, db_path: Path) -> ValidationResult:
    # 1. 单语句 + 顶层 SELECT
    try:
        parsed = sqlglot.parse(sql, dialect="duckdb")
    except sqlglot.errors.ParseError as e:
        return ValidationResult(False, sql, f"SQL parse error: {e}", "non_select")
    if len(parsed) != 1 or parsed[0] is None:
        return ValidationResult(False, sql, "must be exactly 1 statement", "multi_statement")
    stmt = parsed[0]
    if not isinstance(stmt, exp.Select):
        return ValidationResult(
            False, sql, f"top-level must be SELECT, got {type(stmt).__name__}", "non_select",
        )

    # 2. 表白名单
    used_tables = {
        t.name for t in stmt.find_all(exp.Table) if t.name
    }
    forbidden = used_tables - _TABLE_WHITELIST
    if forbidden:
        return ValidationResult(
            False, sql,
            f"tables not allowed: {sorted(forbidden)} (whitelist: {sorted(_TABLE_WHITELIST)})",
            "table_blacklist",
        )

    # 3. 禁外部访问函数（regex 比 AST 鲁棒：捕获 read_csv 内嵌于 CTE 等情况）
    m = _EXTERNAL_FN_RE.search(sql)
    if m:
        return ValidationResult(
            False, sql, f"external function not allowed: {m.group(1)}", "external_fn",
        )

    # 4. Auto-LIMIT 注入
    if not _has_top_level_limit(stmt):
        stmt.set("limit", exp.Limit(expression=exp.Literal.number(10000)))
        sql = stmt.sql(dialect="duckdb")

    # 5. EXPLAIN dry-run（read-only 连接；EXPLAIN 不执行 query）
    import duckdb
    try:
        with duckdb.connect(str(db_path), read_only=True) as con:
            con.execute(f"EXPLAIN {sql}")
    except Exception as e:  # noqa: BLE001
        return ValidationResult(
            False, sql, f"EXPLAIN failed: {e}", "explain_fail",
        )

    return ValidationResult(True, sql, None, None)


def _has_top_level_limit(stmt: exp.Select) -> bool:
    """检测顶层 SELECT 是否已有 LIMIT（不递归子查询）."""
    return stmt.args.get("limit") is not None
```

### 2.3 失败信息透传给 Refiner / 前端

`error` 字段是给 LLM 看的人话。每个 `error_kind` 对应固定文案（让 LLM 易理解修法）：

| error_kind | error 文本格式（示例） |
|---|---|
| `non_select` | `"SQL parse error: ..."` 或 `"top-level must be SELECT, got Drop"` |
| `multi_statement` | `"must be exactly 1 statement"` |
| `table_blacklist` | `"tables not allowed: ['users'] (whitelist: ['dws_loan_daily_snapshot', ...])"` |
| `external_fn` | `"external function not allowed: read_csv"` |
| `explain_fail` | `"EXPLAIN failed: Catalog Error: Column 'age' not in table"` |

### 2.4 Auto-LIMIT 详细行为

- 顶层 SELECT 没 `LIMIT` → 注入 `LIMIT 10000`
- 顶层有 `LIMIT 50` → 不动（用户/LLM 显式给的赢）
- CTE / 子查询里的 LIMIT 不算"顶层"
- 阈值 10000 写死；Phase 4c 可参数化

### 2.5 验证 EXPLAIN 不执行

DuckDB `EXPLAIN <select>` 仅生成查询计划，不读数据、不写文件。read-only 连接进一步保险。

---

## 3. Refiner agent

### 3.1 接口

`xs_abi/agents/refiner.py`：

```python
from pydantic import BaseModel
from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.base import LLMClient


class _RefinerResponse(BaseModel):
    sql: str
    rationale: str


async def refine(
    bad_sql: str,
    error: str,
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """Validator 失败后单轮重写。返 (new_sql, rationale).

    把 Validator 错误信息 + 上次坏 SQL + 原 user_query + intent 一并给 LLM,
    要求生成"修正版"SQL.
    """
    user_prompt = render_prompt(
        "refiner",
        user_query=user_query,
        parsed_intent_json=intent.model_dump_json(),
        bad_sql=bad_sql,
        error=error,
    )
    resp = await llm.complete_json(
        system="你是 SQL 修正助手。严格按 JSON 返回 {sql, rationale}。",
        user=user_prompt,
        schema=_RefinerResponse,
        temperature=0.0,
    )
    return resp.sql.strip(), f"Refiner · {resp.rationale}"
```

### 3.2 Prompt（`xs_abi/agents/prompts/refiner.j2`）

```jinja
你是 SQL 修正助手。上次生成的 SQL 被 Validator 拒绝，请根据错误重写。

原用户问题：{{ user_query }}
解析意图：{{ parsed_intent_json }}

上次 SQL：
{{ bad_sql }}

Validator 拒绝原因：{{ error }}

约束（与初次生成一致）：
- 只允许 SELECT，单条语句
- 表只能用白名单：dws_loan_daily_snapshot / dwd_loan_apply / dws_model_monitor_daily / dwd_collection_case
- 禁止 read_csv / read_parquet / httpfs 等外部访问
- 默认排除核销：loan_status IN ('NORMAL', 'OVERDUE')

返回 JSON: {"sql": "...", "rationale": "<≤30 字 修正点>"}
```

### 3.3 不做的

- ❌ 重新调 Validator（让 orchestrator 调，单一职责）
- ❌ 携带完整 schema DDL（已在原 prompt context；过长干扰；没救就该挂）
- ❌ Metric 重新选择（坚持 Composer 选定的 path）
- ❌ ≥ 2 轮（B 标准版决策）

---

## 4. Orchestrator topology + state 改动

### 4.1 新拓扑

```
START → Planner → EntityLinker
   │
   ├─ A path → Composer → Executor → VizPicker → END
   │
   └─ C path → Composer → Validator
                              │
                              ├─ ok ─→ Executor → VizPicker → END
                              │
                              └─ fail ─→ ┌─ refine_count==0 → Refiner → Validator (loop once)
                                          └─ refine_count>=1 → END(error)
```

### 4.2 新增 LangGraph 节点

`xs_abi/agents/orchestrator.py`：

```python
def _make_validator_node(db_path: Path):
    async def node(state: QueryState) -> QueryState:
        from xs_abi.agents.validator import validate
        t0 = time.time()
        result = validate(state.generated_sql or "", db_path)
        duration = int((time.time() - t0) * 1000)
        state.validator_passed = result.ok
        if result.ok:
            state.generated_sql = result.sql  # 可能注入了 LIMIT
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="success",
                summary="✓ 5 项校验通过",
                detail={"sql": result.sql},
            ))
        else:
            state.validation_error = result.error
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="failed",
                summary=f"✗ {result.error_kind}: {result.error[:50]}",
                detail={"error": result.error, "error_kind": result.error_kind},
            ))
        return state
    return node


def _make_refiner_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        from xs_abi.agents.refiner import refine
        t0 = time.time()
        try:
            new_sql, rationale = await refine(
                bad_sql=state.generated_sql or "",
                error=state.validation_error or "",
                intent=state.parsed_intent,
                user_query=state.user_query,
                llm=llm,
            )
            state.generated_sql = new_sql
            state.composer_rationale = rationale
            state.refine_count += 1
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Refiner", duration_ms=duration, status="success",
                summary=rationale,
                detail={"sql": new_sql, "refine_count": state.refine_count},
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Refiner failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Refiner", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node
```

### 4.3 路由（新增 2 个 + 改 1 个）

```python
def _route_after_composer(state: QueryState) -> Literal["validator", "executor", "end_error"]:
    """C 路径过 Validator；A 路径直接 Executor."""
    if state.execution_error:
        return "end_error"
    if state.sql_path == "A":
        return "executor"
    return "validator"


def _route_after_validator(state: QueryState) -> Literal["executor", "refiner", "end_error"]:
    if state.execution_error:
        return "end_error"
    if state.validator_passed:
        return "executor"
    if state.refine_count >= 1:
        return "end_error"  # 用尽 retry
    return "refiner"
```

### 4.4 build_graph 改动

```python
g.add_node("validator", _make_validator_node(db_path))
g.add_node("refiner", _make_refiner_node(llm))

# 替换原来的 g.add_edge("composer", "executor")
g.add_conditional_edges(
    "composer", _route_after_composer,
    {"validator": "validator", "executor": "executor", "end_error": END},
)
g.add_conditional_edges(
    "validator", _route_after_validator,
    {"executor": "executor", "refiner": "refiner", "end_error": END},
)
g.add_edge("refiner", "validator")  # Refiner 后回 Validator 复检
```

### 4.5 QueryState 新增字段

`xs_abi/agents/state.py`：

```python
class QueryState(_Base):
    ...existing fields...
    refine_count: int = 0                     # 已存在；Phase 4b 真正用上
    validator_passed: bool | None = None      # NEW: None=未跑，True/False=结果
    validation_error: str | None = None       # NEW: 给 Refiner / 前端用
```

### 4.6 name_map 更新（流式事件 → 前端契约）

```python
name_map = {
    "planner": "Planner",
    "entity_linker": "Entity Linker",
    "composer": "SQL Composer",
    "validator": "Validator",                  # NEW
    "refiner": "Refiner",                      # NEW
    "executor": "Executor",
    "viz_picker": "Viz Picker",
}
```

前端右侧轨迹自动多显示 1-2 步（StateUpdate 契约不变；前端零修改）。

---

## 5. 前端 error UX

### 5.1 现状（Phase 3 留的占位）

`xs_abi/app/state.py:46`：

```python
def fail_query(self, error: str) -> None:
    self.is_loading = False
    # Phase 3 加 failure_state 字段        ← 没实现，错误文字被丢
```

主区 UI 看见 `result is None` → 渲染空态，错误信息消失。

### 5.2 改动

`xs_abi/app/state.py`：

```python
@dataclass
class AppState:
    ...existing...
    error_message: str | None = None         # NEW

    def start_query(self, query: str) -> None:
        ...existing...
        self.error_message = None             # 新查询清空

    def fail_query(self, error: str) -> None:
        self.is_loading = False
        self.error_message = error            # 不再丢
```

### 5.3 新组件 `xs_abi/app/components/failure_card.py`

```python
"""失败状态卡 — 替代主区空态显示给用户看."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def failure_card(state: AppState) -> None:
    with ui.column().classes("w-full h-full items-center justify-center gap-3 p-6"):
        ui.label("⚠").style(f"font-size: 48px; color: {COLORS['danger']};")
        ui.label("查询失败").style(f"font-size: 16px; color: {COLORS['text']};")
        ui.label(state.error_message or "未知错误").style(
            f"font-size: 13px; color: {COLORS['text_dim']}; "
            f"max-width: 600px; text-align: center; word-break: break-word;"
        )
        last_failed = next(
            (s for s in reversed(state.agent_steps) if s.status == "failed"),
            None,
        )
        if last_failed:
            ui.label(f"故障点：{last_failed.name}").style(
                f"font-size: 11px; color: {COLORS['text_dim']};"
            )
```

### 5.4 主区分发（`xs_abi/app/main.py::_refresh`）

```python
if state.is_loading:
    # spinner ...
elif state.error_message:                 # NEW: 优先于 result
    failure_card(state)
elif state.result is not None:
    result_view(state)
else:
    empty_state(on_submit)
```

### 5.5 theme.py 检查

如果 `COLORS` dict 没 `danger` 键，加：

```python
COLORS = {
    ...existing...
    "danger": "#dc2626",   # NEW: tailwind red-600 标准
}
```

### 5.6 前端契约（不变）

- `StateUpdate` 数据形状不变
- `QueryResult` / `AgentStep` 字段不变
- 新增的 Validator / Refiner agent 步骤通过现有 `agent_started` / `agent_completed` 事件流走，前端自动显示在右侧轨迹里
- 失败时 orchestrator emit `kind="error"` → `app/api.py` → AppState.fail_query → `error_message` set → main 显示 failure_card

---

## 6. 测试金字塔

| 层 | 数量 | 内容 |
|---|---|---|
| Validator 单元 (`test_agents_validator.py`) | ~12 | 5 检查正/反例 + auto-LIMIT 注入正/反 + EXPLAIN 失败 |
| Refiner 单元 (`test_agents_refiner.py`) | ~4 | mock LLM：prompt 含原 query / bad_sql / error / 返 (sql, rationale) |
| Orchestrator 集成 (test_agents_orchestrator.py +) | +5 | C path Validator 通过 / Validator fail → Refiner 修好 / Refiner 仍 fail → END error / A path 跳过 Validator / refine_count 限制 |
| 前端 (`test_app_failure_card.py`) | ~3 | error_message 设置/清空 / agent_steps 含 failed → 显示故障点 |
| App API 集成 | +2 | run_query 触发 Validator 失败 → AppState.error_message |
| **总计新增** | **~26** | mock，秒级 |

合计 253 (Phase 4a) + 26 = **~279 tests**。

---

## 7. 风险

| 风险 | 缓解 |
|---|---|
| sqlglot 解析失败（罕见 SQL）| 直接判 `non_select` / `multi_statement`；不抛异常 |
| EXPLAIN 副作用（DuckDB 加载文件）| read-only 连接 + DuckDB EXPLAIN 不执行查询，只生成计划 |
| Refiner 慢（qwen3.6-plus 单次 60s）| Validator fail → Refiner 一次 → Validator 一次 → 最坏 2 次 LLM ≈ 120-180s（用户已知；Phase 4 系列没换 LLM；UAT 文档警示）|
| Refiner JSON 出错 | OpenAICompatClient 已有 schema retry 兜底；超过抛 LLMError → orchestrator 报错 |
| Auto-LIMIT 撞用户 LIMIT | sqlglot 检测顶层；已有不覆盖；CTE 内 LIMIT 不算顶层 |
| sqlglot 对 DuckDB 方言支持 | sqlglot 30.x 显式支持 DuckDB；测试覆盖 strftime / EXTRACT(QUARTER...) 等 phase4a 产生的 SQL |
| validator 把合法 SQL 误判（false positive）| 测试覆盖 Phase 4a 6 个 metric × 几种形态产生的 SQL 都能过 Validator |

---

## 8. 决策摘要

| # | 决策 |
|---|---|
| P4b-01 | 范围 B：Validator + 单轮 Refiner + 前端 error UX |
| P4b-02 | Validator 仅 C 路径（A 信任 per-metric composer，0 延迟）|
| P4b-03 | 5 检查：单 SELECT / 顶层 SELECT / 表白名单 / 禁外部 fn / EXPLAIN dry-run |
| P4b-04 | Auto-LIMIT 阈值 10000；缺则注入，已有不覆盖 |
| P4b-05 | sqlglot 做 AST 校验 + LIMIT 注入；regex 单独做外部函数关键字过滤（双保险）|
| P4b-06 | Refiner 单轮上限；用尽后 END(error)；Phase 4c 不引入多轮 |
| P4b-07 | Refiner prompt 含 user_query + intent + bad_sql + validator error |
| P4b-08 | Validator + Refiner 各做 LangGraph 节点（不嵌进 composer 节点）|
| P4b-09 | 前端 AppState 加 error_message + failure_card 组件；不动 result_view |
| P4b-10 | 工作量 3-4 天 |

---

## 9. 开发里程碑

| 天 | 内容 | 验收 |
|---|---|---|
| Day 1 上午 | Validator 实现（sqlglot AST 4 检查 + EXPLAIN）+ 12 单测 | 单测全绿 |
| Day 1 下午 | Refiner 实现 + prompt + 4 单测 | mock LLM 跑通 |
| Day 2 | Orchestrator 节点 + 路由改 + 5 集成测试 | 完整 C 路径 retry 跑通 |
| Day 3 | 前端 AppState.error_message + failure_card + 3 测试 | 浏览器手测：注入危险 SQL → 看到 failure card |
| Day 4 | UAT 重跑 5 题（含触发 Refiner 的 case）+ README + 完整集成测试 | 全套 ≥ 279 + UAT 验收通过 |

---

## 10. 与 Phase 4 后续子阶段的边界

| 子阶段 | 范围 |
|---|---|
| 4a ✓ | A 路径扩展（GROUP BY + 时间序列 + 二维交叉）|
| **4b（本稿）** | C 路径 Validator + 单轮 Refiner + 前端 error UX |
| 4c | Benchmark 30 题评测集 + Golden SQL 库分层检索（取代 hardcoded few-shot；接入 Validator 指纹比对层）|
| 4d | Clarifier 反问 + Value Linker 独立 agent + Critic |
| 4e | 语义层扩 4 → 12-15 metric |

---

*—— Phase 4b 设计稿 END ——*
