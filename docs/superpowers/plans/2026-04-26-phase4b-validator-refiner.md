# Phase 4b (Validator + Refiner + Frontend Error UX) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 LLM 自由生成的 C 路径 SQL 加 5 项沙箱校验闸门 + 单轮 LLM 重写 retry；前端把失败原因显示出来（替代静默回空态）。

**Architecture:** 两个新 LangGraph agent 节点 (`validator` 用 sqlglot AST + DuckDB EXPLAIN dry-run；`refiner` 单轮 LLM 重写)。Orchestrator 拓扑改为 `Composer → (A: Executor) | (C: Validator → ok? Executor / fail? Refiner → Validator → ok? Executor / 仍 fail? END error)`。`refine_count` 字段限制单轮。前端 `AppState.error_message` 字段 + `failure_card` 组件 + 主区分发优先级 (loading > error > result > empty)。

**Tech Stack:** 已有（sqlglot 30.x、DuckDB、LangGraph 1.1、NiceGUI、pytest）。无新依赖。

**Out of Scope（推到 4c+）：** Golden SQL 库 / 指纹比对（4c）、≥2 轮 retry、Critic / Clarifier（4d）、A 路径过 Validator。

**验收标准：**
- `pytest -v` ≥ 279 全绿
- `pytest -m llm_real` 5 cassette 仍全绿（C 路径需过 Validator，但 cassette SQL 应能过）
- 危险 SQL（`DROP TABLE x`、`read_csv('/tmp/x')`、多语句）→ Validator 拒、Refiner 救一次、再失败 → 前端 failure card
- LLM 写错列名 → Validator EXPLAIN fail → Refiner 修 → 通过
- 浏览器手测：触发任意失败 → 主区显示 ⚠ 卡 + 错误文 + 故障 agent 名

---

## File Structure

```
xs_abi/agents/
├── validator.py                     # NEW: validate(sql, db_path) -> ValidationResult
├── refiner.py                       # NEW: refine(bad_sql, error, intent, query, llm) -> (sql, rationale)
├── prompts/
│   └── refiner.j2                   # NEW
├── state.py                         # MODIFY: + validator_passed, validation_error
└── orchestrator.py                  # MODIFY: 2 节点 + 2 路由 + 拓扑 + name_map

xs_abi/app/
├── state.py                         # MODIFY: + error_message field + start/fail_query 行为
├── main.py                          # MODIFY: _refresh 加 error_message 分支
├── theme.py                         # MODIFY: COLORS 加 'danger' 键
└── components/
    └── failure_card.py              # NEW

tests/
├── test_agents_validator.py         # NEW (~12 tests)
├── test_agents_refiner.py           # NEW (~4)
├── test_agents_orchestrator.py      # MODIFY: 老 executor_failure 改写 + 5 新集成测试
├── test_app_state.py                # MODIFY: + error_message 测试
├── test_app_failure_card.py         # NEW (~3)
└── test_app_api_phase3.py           # MODIFY: + 1 错误传递测试
```

---

## Task 1: Validator skeleton + 单 SELECT + 表白名单

**Files:**
- Create: `xs_abi/agents/validator.py`
- Create: `tests/test_agents_validator.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_validator.py`**

```python
"""Validator agent — sqlglot AST + DuckDB EXPLAIN 沙箱校验."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.agents.validator import ValidationResult, validate


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_simple_select_passes(db_path):
    sql = "SELECT 1 AS x"
    r = validate(sql, db_path)
    assert r.ok is True
    assert r.error is None
    assert r.error_kind is None


def test_drop_statement_rejected(db_path):
    r = validate("DROP TABLE dws_loan_daily_snapshot", db_path)
    assert r.ok is False
    assert r.error_kind == "non_select"


def test_multi_statement_rejected(db_path):
    r = validate("SELECT 1; SELECT 2", db_path)
    assert r.ok is False
    assert r.error_kind == "multi_statement"


def test_unparseable_sql_rejected(db_path):
    r = validate("THIS IS NOT SQL AT ALL", db_path)
    assert r.ok is False
    # parse error 归到 non_select（顶层非 SELECT）
    assert r.error_kind in ("non_select", "multi_statement")


def test_table_in_whitelist_passes(db_path):
    sql = "SELECT COUNT(*) FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is True


def test_table_not_in_whitelist_rejected(db_path):
    sql = "SELECT COUNT(*) FROM users_secret"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "table_blacklist"
    assert "users_secret" in r.error
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_agents_validator.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/agents/validator.py` 骨架（含表白名单、单 SELECT、非 SELECT 拒；其余分支占位）**

```python
"""Validator agent — C 路径 SQL 沙箱校验.

5 项检查 + auto-LIMIT 注入：
1. sqlglot 解析必须恰好 1 条语句
2. 顶层必须是 SELECT
3. FROM/JOIN 表名 ⊂ 白名单
4. 禁外部访问函数（read_csv / read_parquet / httpfs / glob 等）
5. EXPLAIN dry-run 必须无错（read-only 连接）
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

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


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    sql: str
    error: str | None = None
    error_kind: Literal[
        "multi_statement", "non_select", "table_blacklist",
        "external_fn", "explain_fail",
    ] | None = None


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
            False, sql,
            f"top-level must be SELECT, got {type(stmt).__name__}",
            "non_select",
        )

    # 2. 表白名单
    used_tables = {t.name for t in stmt.find_all(exp.Table) if t.name}
    forbidden = used_tables - _TABLE_WHITELIST
    if forbidden:
        return ValidationResult(
            False, sql,
            f"tables not allowed: {sorted(forbidden)} (whitelist: {sorted(_TABLE_WHITELIST)})",
            "table_blacklist",
        )

    # 3. 禁外部访问函数（regex 比 AST 鲁棒：捕获嵌套 CTE 等情况）
    m = _EXTERNAL_FN_RE.search(sql)
    if m:
        return ValidationResult(
            False, sql, f"external function not allowed: {m.group(1)}",
            "external_fn",
        )

    # 4 & 5: auto-LIMIT + EXPLAIN — 留 Task 2 实现，先返 ok 让前面 6 测试过
    return ValidationResult(True, sql, None, None)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_validator.py -v`
Expected: PASS（6/6 — 当前任务覆盖的测试）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/validator.py tests/test_agents_validator.py
git commit -m "feat(validator): skeleton + single-SELECT + table whitelist checks"
```

---

## Task 2: Validator 完整化 — 外部函数 + auto-LIMIT + EXPLAIN dry-run

**Files:**
- Modify: `xs_abi/agents/validator.py`
- Modify: `tests/test_agents_validator.py`

- [ ] **Step 1: 在 `tests/test_agents_validator.py` 末尾追加 6 个测试**

```python
def test_read_csv_rejected(db_path):
    sql = "SELECT * FROM read_csv('/tmp/leaked.csv')"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "external_fn"
    assert "read_csv" in r.error


def test_httpfs_rejected(db_path):
    sql = "SELECT * FROM httpfs('http://evil/x')"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "external_fn"


def test_auto_limit_injected_when_missing(db_path):
    sql = "SELECT COUNT(*) FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is True
    assert "LIMIT 10000" in r.sql.upper().replace(" ", " ")


def test_existing_limit_not_overridden(db_path):
    sql = "SELECT * FROM dws_loan_daily_snapshot LIMIT 50"
    r = validate(sql, db_path)
    assert r.ok is True
    # 用户显式给的赢；不应把 50 改成 10000
    assert "LIMIT 50" in r.sql or "limit 50" in r.sql.lower()
    assert "10000" not in r.sql


def test_explain_fails_on_unknown_column(db_path):
    sql = "SELECT nonexistent_column FROM dws_loan_daily_snapshot"
    r = validate(sql, db_path)
    assert r.ok is False
    assert r.error_kind == "explain_fail"


def test_phase4a_real_sql_passes(db_path):
    """Phase 4a 实际 builder 产出的 SQL 必须能过 Validator."""
    sql = (
        "SELECT strftime(stat_date, '%Y-%m') AS month, "
        "SUM(principal_balance) AS principal_balance "
        "FROM dws_loan_daily_snapshot "
        "WHERE loan_status IN ('NORMAL', 'OVERDUE') "
        "AND stat_date BETWEEN DATE '2025-04-01' AND DATE '2026-03-31' "
        "GROUP BY month ORDER BY month"
    )
    r = validate(sql, db_path)
    assert r.ok is True, f"Phase 4a SQL should pass: {r.error}"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_validator.py -v -k "read_csv or httpfs or auto_limit or existing_limit or explain_fails or phase4a_real"`
Expected: 部分 FAIL（external_fn 检测和 EXPLAIN 还没实现）。

- [ ] **Step 3: 完整实现 `xs_abi/agents/validator.py`**

整个文件覆盖：

```python
"""Validator agent — C 路径 SQL 沙箱校验.

5 项检查 + auto-LIMIT 注入：
1. sqlglot 解析必须恰好 1 条语句
2. 顶层必须是 SELECT
3. FROM/JOIN 表名 ⊂ 白名单
4. 禁外部访问函数（read_csv / read_parquet / httpfs / glob 等）
5. EXPLAIN dry-run 必须无错（read-only 连接）

Auto-LIMIT：顶层 SELECT 没 LIMIT 时注入 LIMIT 10000；已有不覆盖.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb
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

_AUTO_LIMIT = 10000


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    sql: str
    error: str | None = None
    error_kind: Literal[
        "multi_statement", "non_select", "table_blacklist",
        "external_fn", "explain_fail",
    ] | None = None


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
            False, sql,
            f"top-level must be SELECT, got {type(stmt).__name__}",
            "non_select",
        )

    # 2. 表白名单
    used_tables = {t.name for t in stmt.find_all(exp.Table) if t.name}
    forbidden = used_tables - _TABLE_WHITELIST
    if forbidden:
        return ValidationResult(
            False, sql,
            f"tables not allowed: {sorted(forbidden)} (whitelist: {sorted(_TABLE_WHITELIST)})",
            "table_blacklist",
        )

    # 3. 禁外部访问函数（regex 比 AST 鲁棒：捕获嵌套 CTE 等情况）
    m = _EXTERNAL_FN_RE.search(sql)
    if m:
        return ValidationResult(
            False, sql, f"external function not allowed: {m.group(1)}",
            "external_fn",
        )

    # 4. Auto-LIMIT 注入（顶层缺则加，有则不动）
    if stmt.args.get("limit") is None:
        stmt.set("limit", exp.Limit(expression=exp.Literal.number(_AUTO_LIMIT)))
        sql = stmt.sql(dialect="duckdb")

    # 5. EXPLAIN dry-run（read-only；EXPLAIN 仅生成计划，不执行查询）
    try:
        with duckdb.connect(str(db_path), read_only=True) as con:
            con.execute(f"EXPLAIN {sql}")
    except Exception as e:  # noqa: BLE001
        return ValidationResult(
            False, sql, f"EXPLAIN failed: {e}", "explain_fail",
        )

    return ValidationResult(True, sql, None, None)
```

- [ ] **Step 4: 跑全部 Validator 测试通过**

Run: `pytest tests/test_agents_validator.py -v`
Expected: PASS（12/12）。

- [ ] **Step 5: 跑全套确认未破坏**

Run: `pytest tests/ -q`
Expected: 253 + 12 = 265 passed。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/agents/validator.py tests/test_agents_validator.py
git commit -m "feat(validator): add external-fn ban + auto-LIMIT injection + EXPLAIN dry-run"
```

---

## Task 3: Refiner agent + prompt

**Files:**
- Create: `xs_abi/agents/refiner.py`
- Create: `xs_abi/agents/prompts/refiner.j2`
- Create: `tests/test_agents_refiner.py`

- [ ] **Step 1: 写 `xs_abi/agents/prompts/refiner.j2`**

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

- [ ] **Step 2: 写失败的测试 `tests/test_agents_refiner.py`**

```python
"""Refiner agent — 单轮 LLM 重写."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.agents.refiner import refine
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


class _RefinerResp(BaseModel):
    sql: str
    rationale: str


@pytest.mark.asyncio
async def test_refine_returns_new_sql_and_rationale():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot",
                    rationale="改用白名单表"),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    sql, rationale = await refine(
        bad_sql="SELECT * FROM users_secret",
        error="tables not allowed: ['users_secret']",
        intent=intent,
        user_query="客户数",
        llm=mock,
    )
    assert "dws_loan_daily_snapshot" in sql
    assert "Refiner" in rationale
    assert "改用白名单表" in rationale


@pytest.mark.asyncio
async def test_refine_prompt_contains_all_context():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT 1", rationale="ok"),
    ])
    intent = ParsedIntent(metrics=["foo"])
    await refine(
        bad_sql="DROP TABLE x",
        error="top-level must be SELECT, got Drop",
        intent=intent,
        user_query="原始问题",
        llm=mock,
    )
    user_prompt = mock.calls[0]["user"]
    assert "原始问题" in user_prompt
    assert "DROP TABLE x" in user_prompt
    assert "top-level must be SELECT" in user_prompt
    assert "foo" in user_prompt  # parsed_intent_json 含 metric


@pytest.mark.asyncio
async def test_refine_strips_sql_whitespace():
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="  \n  SELECT 1  \n  ", rationale="trim"),
    ])
    sql, _ = await refine(
        bad_sql="x", error="y",
        intent=ParsedIntent(metrics=["m"]),
        user_query="q", llm=mock,
    )
    assert sql == "SELECT 1"


@pytest.mark.asyncio
async def test_refine_temperature_is_zero():
    """Refiner 用 temperature=0 保证确定性（同 Composer C 一致）."""
    mock = MockLLMClient(json_responses=[
        _RefinerResp(sql="SELECT 1", rationale="ok"),
    ])
    await refine(
        bad_sql="x", error="y",
        intent=ParsedIntent(metrics=["m"]),
        user_query="q", llm=mock,
    )
    assert mock.calls[0]["temperature"] == 0.0
```

- [ ] **Step 3: 跑测试确认失败**

Run: `pytest tests/test_agents_refiner.py -v`
Expected: FAIL（refine 不存在）。

- [ ] **Step 4: 写 `xs_abi/agents/refiner.py`**

```python
"""Refiner agent — Validator 失败后单轮 LLM 重写."""
from __future__ import annotations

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
    """拿 Validator 错误信息 + 上次坏 SQL 让 LLM 重写一次。返 (new_sql, rationale)."""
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

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_agents_refiner.py -v`
Expected: PASS（4/4）。

- [ ] **Step 6: 跑全套确认未破坏**

Run: `pytest tests/ -q`
Expected: 265 + 4 = 269 passed。

- [ ] **Step 7: 提交**

```bash
git add xs_abi/agents/refiner.py xs_abi/agents/prompts/refiner.j2 tests/test_agents_refiner.py
git commit -m "feat(refiner): single-shot LLM rewrite on Validator failure"
```

---

## Task 4: QueryState fields + Orchestrator integration

**Files:**
- Modify: `xs_abi/agents/state.py`
- Modify: `xs_abi/agents/orchestrator.py`
- Modify: `tests/test_agents_state.py`
- Modify: `tests/test_agents_orchestrator.py`

- [ ] **Step 1: 修改 `xs_abi/agents/state.py`，QueryState 加 2 个字段**

定位 `QueryState` 类（约 line 30-50），在末尾追加 `validator_passed` 和 `validation_error`：

```python
class QueryState(_Base):
    user_query: str
    parsed_intent: ParsedIntent | None = None
    linked_metrics: list[LinkedMetric] = Field(default_factory=list)
    sql_path: Literal["A", "C"] | None = None
    generated_sql: str | None = None
    composer_rationale: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[list] = Field(default_factory=list)
    execution_error: str | None = None
    chart_type: str | None = None
    chart_option: dict | None = None
    agent_trace: list[AgentStep] = Field(default_factory=list)
    refine_count: int = 0
    validator_passed: bool | None = None         # NEW
    validation_error: str | None = None          # NEW
```

- [ ] **Step 2: 在 `tests/test_agents_state.py` 加 1 个测试验证新字段默认值**

```python
def test_query_state_validator_fields_default_none():
    from xs_abi.agents.state import QueryState
    s = QueryState(user_query="x")
    assert s.validator_passed is None
    assert s.validation_error is None
```

- [ ] **Step 3: 跑 state 测试通过**

Run: `pytest tests/test_agents_state.py -v`
Expected: PASS（含新测试）。

- [ ] **Step 4: 修改 `xs_abi/agents/orchestrator.py` — 加 Validator/Refiner 节点 + 路由 + 拓扑**

整个文件覆盖：

```python
"""LangGraph 编排 — 拼装 agent 节点 + Executor + 流式 events.

拓扑（Phase 4b 加 Validator + Refiner）：
  START → Planner → EntityLinker
     ├─ A: Composer → Executor → VizPicker → END
     └─ C: Composer → Validator
                          ├─ ok → Executor → VizPicker → END
                          └─ fail → Refiner → Validator (loop once)
                                       ├─ ok → Executor → VizPicker → END
                                       └─ fail (refine_count>=1) → END(error)
  Executor 失败 → 跳过 VizPicker，走 ERROR 出口
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import AsyncIterator, Literal

import duckdb
from langgraph.graph import END, START, StateGraph

from xs_abi.agents.entity_linker import link_entities
from xs_abi.agents.planner import plan
from xs_abi.agents.refiner import refine
from xs_abi.agents.sql_composer import compose_a, compose_c
from xs_abi.agents.state import AgentStep, QueryState
from xs_abi.agents.validator import validate
from xs_abi.agents.viz_picker import pick_viz
from xs_abi.app.api import AgentStep as AppAgentStep
from xs_abi.app.api import QueryResult, StateUpdate
from xs_abi.llm.base import LLMClient
from xs_abi.llm.vector_store import VectorStore


# ============== 节点函数 ==============

def _make_planner_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        t0 = time.time()
        try:
            intent = await plan(state.user_query, llm)
            duration = int((time.time() - t0) * 1000)
            state.parsed_intent = intent
            state.agent_trace.append(AgentStep(
                name="Planner", duration_ms=duration, status="success",
                summary=f"识别 {len(intent.metrics)} 个指标 / {len(intent.dimensions)} 个维度",
                detail={"intent": intent.model_dump()},
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Planner failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Planner", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


def _make_entity_linker_node(llm: LLMClient, vector_store: VectorStore):
    async def node(state: QueryState) -> QueryState:
        t0 = time.time()
        if state.parsed_intent is None:
            state.sql_path = "C"
            return state
        linked, path = await link_entities(state.parsed_intent, vector_store, llm)
        duration = int((time.time() - t0) * 1000)
        state.linked_metrics = linked
        state.sql_path = path
        summary = (
            f"命中 certified · {linked[0].name}" if path == "A" and linked
            else "未命中治理指标，转 C 路径"
        )
        state.agent_trace.append(AgentStep(
            name="Entity Linker", duration_ms=duration, status="success", summary=summary,
            detail={"path": path, "linked": [l.model_dump() for l in linked]},
        ))
        return state
    return node


def _make_composer_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        from xs_abi.data.metrics._builder import UnsupportedDimensions
        t0 = time.time()
        try:
            if state.sql_path == "A":
                try:
                    sql, rationale = compose_a(state.parsed_intent, state.linked_metrics)
                except UnsupportedDimensions as e:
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
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Composer failed: {e}"
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration,
                status="failed", summary=str(e),
            ))
        return state
    return node


def _make_validator_node(db_path: Path):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error or not state.generated_sql:
            return state
        t0 = time.time()
        result = validate(state.generated_sql, db_path)
        duration = int((time.time() - t0) * 1000)
        state.validator_passed = result.ok
        if result.ok:
            state.generated_sql = result.sql  # 可能注入 LIMIT
            state.validation_error = None
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="success",
                summary="✓ 5 项校验通过",
                detail={"sql": result.sql},
            ))
        else:
            state.validation_error = result.error
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="failed",
                summary=f"✗ {result.error_kind}: {(result.error or '')[:50]}",
                detail={"error": result.error, "error_kind": result.error_kind},
            ))
        return state
    return node


def _make_refiner_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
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


def _make_executor_node(db_path: Path):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error or not state.generated_sql:
            return state
        t0 = time.time()
        try:
            with duckdb.connect(str(db_path), read_only=True) as con:
                df = con.execute(state.generated_sql).fetchdf()
            state.columns = list(df.columns)
            state.rows = df.values.tolist()
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="success",
                summary=f"{len(state.rows)} 行",
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"DuckDB error: {e}"
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


def _make_viz_picker_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error:
            return state
        t0 = time.time()
        try:
            result = pick_viz(state.columns, state.rows, state.user_query, llm=llm)
            if asyncio.iscoroutine(result):
                chart_type, option = await result
            else:
                chart_type, option = result
            state.chart_type = chart_type
            state.chart_option = option
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Viz Picker", duration_ms=duration, status="success",
                summary=f"自动选型 → {chart_type}",
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Viz Picker failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Viz Picker", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


# ============== 路由 ==============

def _route_after_linker(state: QueryState) -> Literal["composer", "end_error"]:
    return "end_error" if state.execution_error else "composer"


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
        return "end_error"
    return "refiner"


def _route_after_executor(state: QueryState) -> Literal["viz", "end_error"]:
    return "end_error" if state.execution_error else "viz"


# ============== Graph 构造 ==============

def build_graph(llm: LLMClient, vector_store: VectorStore, db_path: Path):
    g = StateGraph(QueryState)
    g.add_node("planner", _make_planner_node(llm))
    g.add_node("entity_linker", _make_entity_linker_node(llm, vector_store))
    g.add_node("composer", _make_composer_node(llm))
    g.add_node("validator", _make_validator_node(db_path))
    g.add_node("refiner", _make_refiner_node(llm))
    g.add_node("executor", _make_executor_node(db_path))
    g.add_node("viz_picker", _make_viz_picker_node(llm))

    g.add_edge(START, "planner")
    g.add_edge("planner", "entity_linker")
    g.add_conditional_edges(
        "entity_linker", _route_after_linker,
        {"composer": "composer", "end_error": END},
    )
    g.add_conditional_edges(
        "composer", _route_after_composer,
        {"validator": "validator", "executor": "executor", "end_error": END},
    )
    g.add_conditional_edges(
        "validator", _route_after_validator,
        {"executor": "executor", "refiner": "refiner", "end_error": END},
    )
    g.add_edge("refiner", "validator")  # Refiner 后回 Validator 复检
    g.add_conditional_edges(
        "executor", _route_after_executor,
        {"viz": "viz_picker", "end_error": END},
    )
    g.add_edge("viz_picker", END)
    return g.compile()


# ============== 公共 API：流式 events ==============

async def run_graph(
    query: str,
    db_path: Path,
    llm: LLMClient | None = None,
    vector_store: VectorStore | None = None,
) -> AsyncIterator[StateUpdate]:
    if llm is None:
        from xs_abi.llm.base import get_llm_client
        llm = get_llm_client()
    if vector_store is None:
        from xs_abi.llm.vector_store import VectorStore as _VS
        vector_store = _VS(persist_dir=Path("data/chroma"))

    graph = build_graph(llm=llm, vector_store=vector_store, db_path=db_path)
    initial = QueryState(user_query=query)

    name_map = {
        "planner": "Planner",
        "entity_linker": "Entity Linker",
        "composer": "SQL Composer",
        "validator": "Validator",
        "refiner": "Refiner",
        "executor": "Executor",
        "viz_picker": "Viz Picker",
    }

    last_state: QueryState | None = None
    async for event in graph.astream_events(initial, version="v2"):
        kind = event["event"]
        node_name = event.get("name", "")
        ui_name = name_map.get(node_name)
        if not ui_name:
            continue
        if kind == "on_chain_start":
            yield StateUpdate(kind="agent_started", agent=ui_name)
        elif kind == "on_chain_end":
            output = event["data"].get("output")
            if isinstance(output, QueryState):
                last_state = output
                step = output.agent_trace[-1] if output.agent_trace else None
                if step is not None:
                    yield StateUpdate(
                        kind="agent_completed",
                        agent=ui_name,
                        payload=AppAgentStep(
                            name=step.name,
                            duration_ms=step.duration_ms,
                            status=step.status,
                            summary=step.summary,
                            detail=step.detail,
                        ),
                    )

    if last_state is None:
        yield StateUpdate(kind="error", payload="orchestrator returned no state")
        return
    if last_state.execution_error:
        yield StateUpdate(kind="error", payload=last_state.execution_error)
        return
    if last_state.validator_passed is False and last_state.refine_count >= 1:
        # Validator 用尽 retry 仍失败：把 validator_error 当 fatal 报上去
        yield StateUpdate(
            kind="error",
            payload=f"Validator rejected (after refine): {last_state.validation_error}",
        )
        return

    metric = last_state.linked_metrics[0].name if last_state.linked_metrics else "unknown"
    yield StateUpdate(
        kind="final_result",
        payload=QueryResult(
            metric=metric,
            path=last_state.sql_path or "C",
            certified=last_state.sql_path == "A",
            columns=last_state.columns,
            rows=last_state.rows,
            sql=last_state.generated_sql or "",
            chart_type=last_state.chart_type or "table",
            duration_ms=sum(s.duration_ms for s in last_state.agent_trace),
        ),
    )
```

- [ ] **Step 5: 修改既有测试 `tests/test_agents_orchestrator.py::test_run_graph_emits_error_on_executor_failure`**

旧测试假设 `SELECT * FROM nonexistent_table` 走到 Executor 才挂；现在 Validator 会先拦下。改成 SQL 能过 Validator 但 Executor 跑时挂。

定位该测试，整个函数替换为：

```python
@pytest.mark.asyncio
async def test_run_graph_emits_error_on_executor_failure(store, built_db):
    """Executor 阶段失败：SQL 通过 Validator，但 DuckDB 跑时报错（如除零）."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["未知"]),
        _Rerank(selected=None, confidence=0.1, reason="?"),
        # SQL 过 Validator (合法 SELECT、白名单表、无外部 fn、EXPLAIN ok)
        # 但运行时除零（DuckDB EXPLAIN 不抓除零；执行时报）
        _CResp(sql="SELECT 1/0 AS x FROM dws_loan_daily_snapshot LIMIT 1",
              rationale="bad"),
    ])
    error_updates = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
    assert len(error_updates) >= 1
```

- [ ] **Step 6: 在 `tests/test_agents_orchestrator.py` 末尾追加 5 个 Phase 4b 集成测试**

```python
# ===== Phase 4b: Validator + Refiner =====

@pytest.mark.asyncio
async def test_run_graph_a_path_skips_validator(store, built_db):
    """A 路径不过 Validator —— 用治理指标 + 合法维度，应直走 Composer → Executor."""
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.92,
               matched_synonym="余额", reason=""),
    ])
    finals = []
    agents_seen = set()
    async for u in run_graph("在贷余额", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.add(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "A"
    assert "Validator" not in agents_seen  # A 路径完全绕过


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_passes_no_refiner(store, built_db):
    """C 路径 Validator 一次过，不触发 Refiner."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot",
              rationale="未治理"),
    ])
    finals = []
    agents_seen = []
    async for u in run_graph("客户数", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.append(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    assert finals[0].path == "C"
    assert "Validator" in agents_seen
    assert "Refiner" not in agents_seen


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_fails_refiner_fixes(store, built_db):
    """C 路径首次 SQL 过不了 Validator，Refiner 给个合法 SQL，Validator 第二次过."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        # 第 1 次 LLM 返个有禁用函数的 SQL（被 Validator 拒）
        _CResp(sql="SELECT * FROM read_csv('/tmp/leak.csv')", rationale="bad"),
        # Refiner 第 2 次 LLM 返合法 SQL
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot", rationale="改用白名单表"),
    ])
    finals = []
    agents_seen = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "agent_completed":
            agents_seen.append(u.agent)
        elif u.kind == "final_result":
            finals.append(u.payload)
    # Validator 出现 2 次（首次失败 + Refiner 后再过）
    assert agents_seen.count("Validator") == 2
    assert "Refiner" in agents_seen
    assert len(finals) == 1
    assert finals[0].path == "C"


@pytest.mark.asyncio
async def test_run_graph_c_path_refiner_also_fails_emits_error(store, built_db):
    """Refiner 重写后仍过不了 Validator → END(error)."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="DROP TABLE x", rationale="bad"),
        _CResp(sql="DROP TABLE y", rationale="还是 bad"),
    ])
    error_updates = []
    finals = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "error":
            error_updates.append(u.payload)
        elif u.kind == "final_result":
            finals.append(u.payload)
    assert len(error_updates) >= 1
    assert len(finals) == 0
    assert "Validator" in str(error_updates[0]) or "rejected" in str(error_updates[0])


@pytest.mark.asyncio
async def test_run_graph_c_path_validator_injects_limit(store, built_db):
    """Composer C 输出无 LIMIT 的 SQL，Validator 应注入 LIMIT 10000，Executor 跑的是改写后版本."""
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户数"]),
        _Rerank(selected=None, confidence=0.2, reason="?"),
        _CResp(sql="SELECT loan_id FROM dws_loan_daily_snapshot",
              rationale="无 LIMIT"),
    ])
    finals = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        if u.kind == "final_result":
            finals.append(u.payload)
    assert len(finals) == 1
    qr = finals[0]
    assert "LIMIT" in qr.sql.upper()
    assert "10000" in qr.sql
    assert len(qr.rows) <= 10000
```

- [ ] **Step 7: 跑全部 orchestrator 测试通过**

Run: `pytest tests/test_agents_orchestrator.py -v`
Expected: PASS（4 老 + 5 新 = 9，旧 executor_failure 已修订仍 PASS）。

- [ ] **Step 8: 跑全套确认未破坏**

Run: `pytest tests/ -q`
Expected: 269 + 1 (state) + 5 (orchestrator new) = 275 passed。

- [ ] **Step 9: 提交**

```bash
git add xs_abi/agents/state.py xs_abi/agents/orchestrator.py tests/test_agents_state.py tests/test_agents_orchestrator.py
git commit -m "feat(orchestrator): add Validator + Refiner nodes with single-shot retry loop"
```

---

## Task 5: 前端 AppState.error_message + failure_card

**Files:**
- Modify: `xs_abi/app/state.py`
- Modify: `xs_abi/app/theme.py`
- Create: `xs_abi/app/components/failure_card.py`
- Modify: `xs_abi/app/main.py`
- Modify: `tests/test_app_state.py`
- Create: `tests/test_app_failure_card.py`
- Modify: `tests/test_app_theme.py`（如果需要）

- [ ] **Step 1: 在 `tests/test_app_state.py` 末尾追加 3 个测试**

```python
def test_app_state_error_message_default_none():
    from xs_abi.app.state import AppState
    s = AppState()
    assert s.error_message is None


def test_fail_query_sets_error_message():
    from xs_abi.app.state import AppState
    s = AppState()
    s.is_loading = True
    s.fail_query("LLM 超时")
    assert s.is_loading is False
    assert s.error_message == "LLM 超时"


def test_start_query_clears_error_message():
    from xs_abi.app.state import AppState
    s = AppState()
    s.error_message = "上次失败了"
    s.start_query("新问题")
    assert s.error_message is None
```

- [ ] **Step 2: 跑测试确认失败**

Run: `source .venv/bin/activate && pytest tests/test_app_state.py -v -k "error_message"`
Expected: FAIL。

- [ ] **Step 3: 修改 `xs_abi/app/state.py` — 加 error_message 字段 + 行为**

整个文件覆盖：

```python
"""全局应用状态. NiceGUI 的 binding 层会订阅这些字段以反应式刷新 UI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from xs_abi.app.api import AgentStep, QueryResult


_HISTORY_MAX = 5


@dataclass
class AppState:
    current_query: str = ""
    history: list[str] = field(default_factory=list)
    agent_steps: list[AgentStep] = field(default_factory=list)
    result: Optional[QueryResult] = None
    is_loading: bool = False
    expanded_step: Optional[str] = None  # 当前展开的 agent step name
    error_message: Optional[str] = None  # Phase 4b: 失败原因（None=无失败）

    def start_query(self, query: str) -> None:
        self.current_query = query
        self.agent_steps = []
        self.result = None
        self.is_loading = True
        self.expanded_step = None
        self.error_message = None  # 新查询清空上次错误

    def append_agent_step(self, step: AgentStep) -> None:
        # 同名步骤覆盖（避免 started + completed 重复）
        for i, existing in enumerate(self.agent_steps):
            if existing.name == step.name:
                self.agent_steps[i] = step
                return
        self.agent_steps.append(step)

    def finish_query(self, result: QueryResult) -> None:
        self.result = result
        self.is_loading = False
        if self.current_query and self.current_query not in self.history:
            self.history.append(self.current_query)
            self.history = self.history[-_HISTORY_MAX:]

    def fail_query(self, error: str) -> None:
        self.is_loading = False
        self.error_message = error
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_app_state.py -v`
Expected: PASS（含新测试）。

- [ ] **Step 5: 修改 `xs_abi/app/theme.py` — 加 'danger' 颜色**

定位 `COLORS` dict（约 line 5-30），在末尾追加 `"danger"` 键。如果已有，跳过。

```python
# 实际改法依现有结构。最简：在 COLORS 字典末尾加一行
COLORS = {
    # ...existing keys...
    "danger": "#dc2626",   # NEW: tailwind red-600 — failure card 用
}
```

跑现有 theme 测试确保不破：`pytest tests/test_app_theme.py -v`。

- [ ] **Step 6: 写失败的测试 `tests/test_app_failure_card.py`**

```python
"""failure_card 组件 — 主区失败态显示."""
from __future__ import annotations

import pytest
from nicegui import ui
from nicegui.testing import User

from xs_abi.app.api import AgentStep
from xs_abi.app.components.failure_card import failure_card
from xs_abi.app.state import AppState


@pytest.fixture
async def user_simulation():
    from nicegui.testing.user_simulation import user_simulation as _us
    yield _us


async def test_failure_card_shows_error_message(user_simulation):
    state = AppState()
    state.error_message = "LLM 超时"

    def _page():
        failure_card(state)

    async with user_simulation(root=_page) as u:
        await u.open("/")
        await u.should_see("查询失败")
        await u.should_see("LLM 超时")


async def test_failure_card_shows_failed_agent_name(user_simulation):
    state = AppState()
    state.error_message = "Validator 拒绝"
    state.agent_steps = [
        AgentStep(name="Planner", duration_ms=100, status="success", summary="ok"),
        AgentStep(name="Validator", duration_ms=20, status="failed", summary="bad SQL"),
    ]

    def _page():
        failure_card(state)

    async with user_simulation(root=_page) as u:
        await u.open("/")
        await u.should_see("故障点：Validator")


async def test_failure_card_handles_none_message_gracefully(user_simulation):
    state = AppState()
    state.error_message = None  # 不应该来到这里，但容错

    def _page():
        failure_card(state)

    async with user_simulation(root=_page) as u:
        await u.open("/")
        await u.should_see("未知错误")
```

- [ ] **Step 7: 跑测试确认失败**

Run: `pytest tests/test_app_failure_card.py -v`
Expected: FAIL（组件不存在）。

- [ ] **Step 8: 写 `xs_abi/app/components/failure_card.py`**

```python
"""失败状态卡 — 替代主区空态显示给用户看 (Phase 4b)."""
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

- [ ] **Step 9: 跑组件测试通过**

Run: `pytest tests/test_app_failure_card.py -v`
Expected: PASS（3/3）。

- [ ] **Step 10: 修改 `xs_abi/app/main.py::_refresh` — 加 error_message 分支**

定位 `_refresh` 函数（约 line 45-67）。整个函数替换为：

```python
def _refresh() -> None:
    """重新渲染整个页面（Phase 2 简化做法）."""
    main_container.clear()
    with main_container:
        sidebar_left(state, on_submit)
        with ui.column().classes("flex-1 h-full overflow-auto").style(
            "min-width: 0;"  # critical for flex children to shrink
        ):
            if state.is_loading:
                with ui.column().classes(
                    "w-full h-full items-center justify-center gap-2"
                ):
                    ui.spinner(size="32px")
                    ui.label("正在生成...").style(
                        f"font-size: 13px; color: {COLORS['text_dim']};"
                    )
            elif state.error_message:                  # NEW: 优先于 result
                from xs_abi.app.components.failure_card import failure_card
                failure_card(state)
            elif state.result is not None:
                result_view(state)
            else:
                empty_state(on_submit)
        sidebar_right(state)
```

- [ ] **Step 11: 跑既有 e2e 测试确认未破坏**

Run: `pytest tests/test_app_e2e.py -v`
Expected: PASS（M3+ 趋势 chip 流程仍工作）。

- [ ] **Step 12: 跑全套**

Run: `pytest tests/ -q`
Expected: 275 + 3 (state new) + 3 (failure_card) = 281 passed。

- [ ] **Step 13: 提交**

```bash
git add xs_abi/app/state.py xs_abi/app/theme.py xs_abi/app/main.py xs_abi/app/components/failure_card.py tests/test_app_state.py tests/test_app_failure_card.py
git commit -m "feat(app): add error_message + failure_card (replaces silent empty state on failure)"
```

---

## Task 6: UAT + README + 收尾

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/notes/2026-04-25-phase3-uat.md`（追加 Phase 4b 验证段）

- [ ] **Step 1: 跑全套确认 ≥ 281 passed**

Run: `source .venv/bin/activate && pytest tests/ -v`
Expected: ≥ 281 passed。

- [ ] **Step 2: 重启 web 服务**

```bash
kill $(lsof -ti:8080) 2>/dev/null; sleep 1
source .venv/bin/activate && nohup xs-abi web --port 8080 > /tmp/xs-abi-p4b.log 2>&1 &
echo "PID=$!"
```

- [ ] **Step 3: 浏览器手动 UAT 重跑 5 题**

| # | 问题 | Phase 4b 期望 | 备注 |
|---|---|---|---|
| 1 | 近 3 个月放款情况 | A path · line ✓（不变）| 回归 |
| 2 | 在贷余额按产品类型拆 | A path · bar ✓（不变）| 回归 |
| 3 | 30 岁以下客户多少 | C path → Validator → 大概率 LLM 写错列名 → Refiner 修 → 通过 OR Refiner 也错 → ⚠ failure card | 验证完整 retry loop |
| 4 | 客户老王的贷款情况 | C path → Composer 生成；Validator 大概率拒（不知道哪个表查老王）→ Refiner 救 → 仍拒 → ⚠ failure card | 验证 retry exhaustion |
| 5 | 直接构造危险查询（前端不可触发，但通过手动 patch 测）| Validator 拒 + 前端 ⚠ | 沙箱机制 |

记录每题的实际行为到 UAT 文档。

- [ ] **Step 4: 在 `docs/superpowers/notes/2026-04-25-phase3-uat.md` 末尾追加 Phase 4b 验证段**

```markdown

---

# Phase 4b 验证（2026-04-XX，Phase 4b 完成后填）

## 重跑 5 题

| # | 问题 | 路径 | 实际结果 | 备注 |
|---|---|---|---|---|
| 1 | 近 3 个月放款情况 | A | <填写> | A 不过 Validator |
| 2 | 在贷余额按产品类型拆 | A | <填写> | 同上 |
| 3 | 30 岁以下客户多少 | C | <填写> | 验证 Validator + 可能的 Refiner |
| 4 | 客户老王的贷款情况 | C | <填写> | 验证 retry 用尽报错路径 |
| 5 | 危险 SQL（手动） | C | <填写> | 沙箱拒绝 |

## 验收

- [ ] A 路径走完成现绕过 Validator（agent_trace 不出现 Validator step）
- [ ] C 路径合理 SQL 一次过 Validator
- [ ] LLM 写错（如禁用函数 / 列不存在）→ Refiner 修一次
- [ ] Refiner 仍写错 → 主区显示 ⚠ failure card
- [ ] 全套 pytest ≥ 281

## 待调（Phase 4c+）

- 真实 SQL 行为多样，Validator 误判率 = ?（基于实测调整白名单 / 函数禁用集）
- Refiner 单轮修复率 = ?（实测后判断是否值得开 2 轮）
```

- [ ] **Step 5: 在 `README.md` Phase 4a 段后追加 Phase 4b 段**

定位 `## Phase 4a — A 路径扩展` 段末尾，插入：

```markdown

## Phase 4b — C 路径 Validator + Refiner + 前端错误 UX

把 LLM 自由生成的 C 路径 SQL 加沙箱校验闸门：

- **Validator**（仅 C 路径）—— 5 项 sqlglot AST 校验 + DuckDB EXPLAIN dry-run + auto-LIMIT 10000
- **Refiner** —— Validator 失败后单轮 LLM 重写，把错误反馈给 LLM；再失败 → 终止报错
- **前端 error UX** —— `AppState.error_message` + `failure_card` 组件，主区显示故障原因 + 故障 agent 名（替代 Phase 3 之前的静默空态）

A 路径（治理指标）信任 per-metric composer，**不过 Validator**（零延迟）。

详见 [`docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md)。
```

- [ ] **Step 6: 在文档列表追加 Phase 4b 链接**

定位 README 末尾 "## 设计与实施文档" 段，追加：

```markdown
- Phase 4b 设计稿：[`docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md)
- Phase 4b 实施计划：[`docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md`](docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md)
```

- [ ] **Step 7: 更新 README 顶部当前进度**

定位顶部 quote 段，把 Phase 4b 的 ⏳ 改成 ✓。

```markdown
> Phase 4a ✓ 单一 SOT 的 6 个 metric composer + A 路径扩展 + A→C 降级
> Phase 4b ✓ C 路径 Validator + 单轮 Refiner + 前端 error UX
> Phase 4c ⏳ Benchmark 30 题评测集 + Golden SQL 库
```

- [ ] **Step 8: 提交**

```bash
git add README.md docs/superpowers/notes/2026-04-25-phase3-uat.md
git commit -m "docs(phase4b): UAT verification + README section"
```

---

## 验收清单（Phase 4b 完成）

- [ ] `pytest -v` ≥ 281 全绿
- [ ] `pytest -m llm_real` 5 cassette 仍全绿（C 路径 cassette 必须能过 Validator）
- [ ] 浏览器手测 5 题：A 路径绕过 Validator / C 路径过 Validator / Refiner 触发 / Refiner 失败 → ⚠ card
- [ ] `xs_abi/agents/validator.py` 5 项检查 + auto-LIMIT 全绿
- [ ] `xs_abi/agents/refiner.py` 单轮重写 OK
- [ ] `xs_abi/agents/orchestrator.py` Validator/Refiner 节点 + 路由 + name_map 完整
- [ ] `xs_abi/app/components/failure_card.py` 存在
- [ ] `xs_abi/app/state.py::AppState.error_message` 字段 + start/fail_query 行为正确
- [ ] `xs_abi/app/main.py::_refresh` 优先级 loading > error > result > empty
