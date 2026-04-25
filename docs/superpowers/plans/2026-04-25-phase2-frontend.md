# XS_ABI Phase 2 (Frontend PoC) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 NiceGUI 搭出"输入自然语言 → 看到表格+图表+Agent 轨迹"的最小闭环。后端 agent 用 mock（canned 轨迹 + 真实 DuckDB SQL 执行），下一阶段接真实 LangGraph 编排.

**Architecture:** Single-page NiceGUI 应用，三栏布局（指标树 240 / 主区 / 轨迹抽屉 320）。前端通过 `xs_abi/app/api.py` 的 async generator 接口订阅后端流式状态更新，渲染 AG-Grid 数据表 + ECharts 图表 + 折叠态 Agent 时间线. Phase 2 的 api.py 是 mock — 模式匹配 3 类典型问题 → 调 `xs_abi.data.metric_sql` 跑真实 SQL → 返回真实结果 + 编排好的假轨迹.

**Tech Stack:** NiceGUI 2.x（Quasar/Vue 组件 + Python 反应式编程）, ECharts (NiceGUI 内置 `ui.echart`), AG-Grid (NiceGUI 内置 `ui.aggrid`), 现有 duckdb / pydantic 栈. 测试用 NiceGUI 自带的 `nicegui.testing.User` 跑 E2E.

**Out of Scope（Phase 2 不做，Phase 3+ 处理）：** Clarifier 反问 UI / C 路径未治理警告 / 失败状态 / 加载中 agent 实时跳动 / Agent 轨迹展开详情 / 反馈按钮 / 历史持久化 / 真实 LangGraph 编排.

**验收标准:**
- `xs-abi web` 命令启动 NiceGUI 服务，浏览器打开看到三栏布局
- 输入 3 类预设问题之一（"消费贷 M3+ 月度趋势" / "在贷余额" / "审批通过率"），看到真实数据 + 折线图/柱图 + 7 步 agent 轨迹
- 全套 pytest 仍 113+ 通过（不能破坏 Phase 1 测试）
- 至少 1 个 E2E 测试通过（NiceGUI User harness）

---

## File Structure

```
xs_abi/
├── pyproject.toml                  # 加 nicegui>=2.5.0 到 dependencies
└── app/                            # NEW
    ├── __init__.py
    ├── main.py                     # NiceGUI 入口（@ui.page + ui.run）
    ├── theme.py                    # 调色板 + Quasar 主题
    ├── state.py                    # AppState 全局反应式状态
    ├── api.py                      # mock query runner（pattern match → metric_sql → canned trace）
    └── components/
        ├── __init__.py
        ├── empty_state.py          # 初始空态
        ├── result_table.py         # AG-Grid 包装
        ├── result_chart.py         # ECharts + Viz Picker 规则
        ├── result_sql.py           # SQL 高亮显示
        ├── agent_step.py           # 单 agent 步骤卡（仅折叠）
        ├── sidebar_left.py         # 指标树 + 对话历史 + 输入
        ├── sidebar_right.py        # Agent 轨迹时间线
        └── result_view.py          # 主区 Tab 容器（表/图/SQL/轨迹）

xs_abi/cli.py                       # MODIFY: 加 web 子命令

tests/
├── test_app_api.py                 # NEW: api.py 单测
├── test_app_state.py               # NEW: state.py 单测
└── test_app_e2e.py                 # NEW: NiceGUI User E2E
```

---

## Task 1: Scaffold app package + add NiceGUI dependency

**Files:**
- Modify: `pyproject.toml`
- Create: `xs_abi/app/__init__.py`
- Create: `xs_abi/app/components/__init__.py`

- [ ] **Step 1: Add nicegui to dependencies**

Edit `pyproject.toml` — add `"nicegui>=2.5.0"` to the `dependencies` list. Result should look like:

```toml
dependencies = [
    "duckdb>=1.1.0",
    "pydantic>=2.8.0",
    "pyyaml>=6.0",
    "numpy>=1.26",
    "pandas>=2.2",
    "faker>=28.0",
    "typer>=0.12",
    "python-dateutil>=2.9",
    "nicegui>=2.5.0",
]
```

- [ ] **Step 2: Install + verify**

Run:
```bash
cd /Volumes/Macmini_exp/XS_ABI
source .venv/bin/activate
COPYFILE_DISABLE=1 pip install -e ".[dev]"
python -c "import nicegui; print(nicegui.__version__)"
```

Expected: a version string ≥ 2.5.0

- [ ] **Step 3: Create empty package init files**

`xs_abi/app/__init__.py`:

```python
"""XS_ABI 智能问数前端 (NiceGUI)."""
```

`xs_abi/app/components/__init__.py`:

```python
"""UI 组件库."""
```

- [ ] **Step 4: Run pytest to confirm nothing broken**

```bash
pytest -q
```

Expected: 113 tests pass (Phase 1 test suite intact).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml xs_abi/app/__init__.py xs_abi/app/components/__init__.py
git commit -m "feat(app): scaffold NiceGUI app package + add dependency

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: Theme palette

**Files:**
- Create: `xs_abi/app/theme.py`
- Create: `tests/test_app_theme.py`

- [ ] **Step 1: Write failing test**

`tests/test_app_theme.py`:

```python
from __future__ import annotations

from xs_abi.app.theme import COLORS, FONTS, density


def test_colors_has_required_keys():
    required = {
        "bg", "bg_alt", "border", "text", "text_dim", "text_dim2",
        "primary", "success", "success_bg", "warning", "warning_bg",
        "error", "error_bg", "code_bg", "code_text",
    }
    assert required.issubset(set(COLORS.keys()))


def test_colors_are_hex_strings():
    for key, val in COLORS.items():
        assert isinstance(val, str), f"{key} 不是字符串"
        assert val.startswith("#"), f"{key} 不是 hex"


def test_fonts_has_mono_and_sans():
    assert "sans" in FONTS
    assert "mono" in FONTS
    assert "tnum" in FONTS["digits"]  # tabular-nums for numbers


def test_density_compact():
    assert density["row_height"] == 28
    assert density["sidebar_left"] == 240
    assert density["sidebar_right"] == 320
```

- [ ] **Step 2: Run, verify fail**

```bash
pytest tests/test_app_theme.py -v
```

Expected: FAIL (module missing)

- [ ] **Step 3: Implement**

`xs_abi/app/theme.py`:

```python
"""调色板 + 字体 + 密度参数. 见前端 spec §7."""
from __future__ import annotations

COLORS: dict[str, str] = {
    "bg": "#ffffff",
    "bg_alt": "#fafafa",
    "border": "#e5e7eb",
    "text": "#111827",
    "text_dim": "#6b7280",
    "text_dim2": "#9ca3af",
    "primary": "#2563eb",
    "primary_bg": "#eff6ff",
    "success": "#10b981",
    "success_bg": "#ecfdf5",
    "warning": "#f59e0b",
    "warning_bg": "#fffbeb",
    "error": "#ef4444",
    "error_bg": "#fef2f2",
    "code_bg": "#1e293b",
    "code_text": "#e2e8f0",
}

FONTS: dict[str, str] = {
    "sans": '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", '
            '"Microsoft YaHei", sans-serif',
    "mono": '"JetBrains Mono", Menlo, Monaco, "Courier New", monospace',
    "digits": 'font-feature-settings: "tnum";',
}

density: dict[str, int] = {
    "row_height": 28,
    "sidebar_left": 240,
    "sidebar_right": 320,
}
```

- [ ] **Step 4: Run, verify pass**

```bash
pytest tests/test_app_theme.py -v
```

Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/app/theme.py tests/test_app_theme.py
git commit -m "feat(app): add theme palette + fonts + density constants

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: Mock backend API

**Files:**
- Create: `xs_abi/app/api.py`
- Create: `tests/test_app_api.py`

- [ ] **Step 1: Write failing test**

`tests/test_app_api.py`:

```python
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from xs_abi.app.api import (
    StateUpdate,
    QueryResult,
    AgentStep,
    run_query,
    get_metric_tree,
)


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    """造一份 DuckDB 给 api 测试用."""
    from xs_abi.data.build import build
    out = tmp_path_factory.mktemp("api") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


@pytest.mark.asyncio
async def test_run_query_m3_trend_yields_agent_steps(built_db):
    """问 M3+ 趋势应得到 7 步 agent + 一个 final result."""
    updates: list[StateUpdate] = []
    async for update in run_query("消费贷 M3+ 趋势", db_path=built_db):
        updates.append(update)
    # 至少 7 步 agent + 1 final
    agent_kinds = [u.kind for u in updates if u.kind == "agent_completed"]
    assert len(agent_kinds) >= 7
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    result: QueryResult = finals[0].payload
    assert result.metric == "overdue_rate_m3"
    assert result.path == "A"
    assert len(result.rows) > 0
    assert len(result.columns) >= 2


@pytest.mark.asyncio
async def test_run_query_principal_balance(built_db):
    """问在贷余额."""
    updates = [u async for u in run_query("看一下在贷余额", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.metric == "principal_balance"


@pytest.mark.asyncio
async def test_run_query_unknown_pattern_returns_fallback(built_db):
    """匹配不到模板的 query 应返回带 path='C' 的兜底结果."""
    updates = [u async for u in run_query("一些奇怪的问题", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "C"


def test_get_metric_tree_returns_domains():
    """语义层指标树读取."""
    tree = get_metric_tree()
    assert isinstance(tree, list)
    assert len(tree) >= 1
    domain = tree[0]
    assert "domain" in domain
    assert "metrics" in domain
    assert isinstance(domain["metrics"], list)


def test_agent_step_dataclass_fields():
    """AgentStep 必须有 name/duration_ms/status 字段."""
    step = AgentStep(name="Planner", duration_ms=120, status="success", summary="x")
    assert step.name == "Planner"
    assert step.duration_ms == 120
    assert step.status == "success"
```

- [ ] **Step 2: Add asyncio plugin to dev deps**

Edit `pyproject.toml`:

```toml
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.6.5",
]
```

Then add asyncio config to `[tool.pytest.ini_options]`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v --cov=xs_abi --cov-report=term-missing"
asyncio_mode = "auto"
```

Reinstall:

```bash
COPYFILE_DISABLE=1 pip install -e ".[dev]"
```

- [ ] **Step 3: Run, verify fail**

```bash
pytest tests/test_app_api.py -v
```

Expected: FAIL (api module missing)

- [ ] **Step 4: Implement**

`xs_abi/app/api.py`:

```python
"""Phase 2 mock backend API.

模式匹配用户 query → 调 xs_abi.data.metric_sql 跑真实 SQL → 返回真实数据 + canned agent trace.
Phase 3 替换为真实 LangGraph 编排，但 StateUpdate / QueryResult 数据契约不变.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import AsyncIterator, Literal

import duckdb

from xs_abi.data.metric_sql import METRIC_SQL
from xs_abi.semantic.loader import load_directory


# ============== Data contracts ==============

@dataclass
class AgentStep:
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = field(default_factory=dict)


@dataclass
class QueryResult:
    metric: str
    path: Literal["A", "C"]
    certified: bool
    columns: list[str]
    rows: list[list]
    sql: str
    chart_type: str  # "line" | "bar" | "kpi" | "table"
    duration_ms: int


@dataclass
class StateUpdate:
    kind: Literal["agent_started", "agent_completed", "final_result", "error"]
    agent: str | None = None
    payload: object = None


# ============== Pattern matching ==============

_PATTERNS = [
    {
        "regex": re.compile(r"(M3\+?|逾期率|消费贷.*?(率|趋势))", re.IGNORECASE),
        "metric": "overdue_rate_m3",
        "label": "M3+ 逾期率",
        "filters": {"stat_date": "2026-03-31", "product_type": "CL"},
        "chart_type": "line",
    },
    {
        "regex": re.compile(r"(在贷|余额|principal)", re.IGNORECASE),
        "metric": "principal_balance",
        "label": "在贷余额",
        "filters": {"stat_date": "2026-03-31"},
        "chart_type": "kpi",
    },
    {
        "regex": re.compile(r"(通过率|审批|approval)", re.IGNORECASE),
        "metric": "approval_rate",
        "label": "审批通过率",
        "filters": {"month": "2026-03"},
        "chart_type": "kpi",
    },
]


# ============== Public API ==============

async def run_query(
    query: str,
    db_path: Path | None = None,
) -> AsyncIterator[StateUpdate]:
    """运行用户查询，流式返回 agent 进度 + 最终结果."""
    if db_path is None:
        db_path = Path("duckdb/xs_abi.duckdb")

    matched = _match_pattern(query)

    # Step 1: Planner
    yield StateUpdate(kind="agent_started", agent="Planner")
    await asyncio.sleep(0.05)
    if matched:
        planner_summary = f"识别意图: {matched['label']}"
        path: Literal["A", "C"] = "A"
    else:
        planner_summary = "未匹配预定义模式"
        path = "C"
    yield StateUpdate(
        kind="agent_completed", agent="Planner",
        payload=AgentStep("Planner", 120, "success", planner_summary),
    )

    # Step 2: Entity Linker
    yield StateUpdate(kind="agent_started", agent="Entity Linker")
    await asyncio.sleep(0.05)
    if matched:
        linker_summary = f"命中 certified · {matched['metric']}"
    else:
        linker_summary = "未命中治理指标，转 C 路径"
    yield StateUpdate(
        kind="agent_completed", agent="Entity Linker",
        payload=AgentStep("Entity Linker", 85, "success", linker_summary),
    )

    # Step 3: Value Linker
    yield StateUpdate(kind="agent_started", agent="Value Linker")
    await asyncio.sleep(0.03)
    yield StateUpdate(
        kind="agent_completed", agent="Value Linker",
        payload=AgentStep("Value Linker", 32, "success", "维度值映射"),
    )

    # Step 4: SQL Composer
    yield StateUpdate(kind="agent_started", agent="SQL Composer")
    await asyncio.sleep(0.05)
    if matched:
        sql_template = METRIC_SQL[matched["metric"]]
        sql = sql_template(matched["filters"]).strip()
        composer_summary = f"{path} 路径 · 模板组装"
    else:
        # C 路径兜底：随便给一个简单 SQL
        sql = "SELECT COUNT(*) AS row_count FROM dws_loan_daily_snapshot LIMIT 1"
        composer_summary = "C 路径 · LLM 自由生成（mock）"
    yield StateUpdate(
        kind="agent_completed", agent="SQL Composer",
        payload=AgentStep("SQL Composer", 42, "success", composer_summary,
                          detail={"sql": sql, "path": path}),
    )

    # Step 5: Validator
    yield StateUpdate(kind="agent_started", agent="Validator")
    await asyncio.sleep(0.02)
    yield StateUpdate(
        kind="agent_completed", agent="Validator",
        payload=AgentStep("Validator", 8, "success", "语法 ✓ schema ✓ 指纹 ✓ EXPLAIN ✓"),
    )

    # Step 6: Executor
    yield StateUpdate(kind="agent_started", agent="Executor")
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df = con.execute(sql).fetchdf()
    finally:
        con.close()
    columns = list(df.columns)
    rows = df.values.tolist()
    yield StateUpdate(
        kind="agent_completed", agent="Executor",
        payload=AgentStep("Executor", 820, "success",
                          f"{len(rows)} 行 · 沙箱 L1+L2+L3+L5 通过"),
    )

    # Step 7: Viz Picker
    yield StateUpdate(kind="agent_started", agent="Viz Picker")
    await asyncio.sleep(0.01)
    chart_type = matched["chart_type"] if matched else _pick_chart(columns, rows)
    yield StateUpdate(
        kind="agent_completed", agent="Viz Picker",
        payload=AgentStep("Viz Picker", 12, "success", f"自动选型 → {chart_type}"),
    )

    # Final result
    metric = matched["metric"] if matched else "unknown"
    yield StateUpdate(
        kind="final_result",
        payload=QueryResult(
            metric=metric,
            path=path,
            certified=path == "A",
            columns=columns,
            rows=rows,
            sql=sql,
            chart_type=chart_type,
            duration_ms=1119,
        ),
    )


def _match_pattern(query: str) -> dict | None:
    for p in _PATTERNS:
        if p["regex"].search(query):
            return p
    return None


def _pick_chart(columns: list[str], rows: list[list]) -> str:
    """C 路径的图表选型规则简化版."""
    if len(rows) == 1 and len(columns) == 1:
        return "kpi"
    return "table"


def get_metric_tree() -> list[dict]:
    """从语义层加载指标树供左侧栏展示."""
    layer = load_directory(Path("semantic/models"))
    out = []
    for d in layer.domains:
        out.append({
            "domain": d.domain,
            "label": d.description.split("：")[0] if "：" in d.description else d.domain,
            "metrics": [
                {"name": m.name, "label": m.label, "certified": m.certified}
                for m in d.metrics
            ],
        })
    return out
```

- [ ] **Step 5: Run test, verify pass**

```bash
pytest tests/test_app_api.py -v
```

Expected: 6 tests pass.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml xs_abi/app/api.py tests/test_app_api.py
git commit -m "feat(app): add mock query runner + StateUpdate / QueryResult contracts

Pattern-matches 3 canonical questions → real SQL via metric_sql →
canned 7-step agent trace + real DuckDB result. Phase 3 will replace
with real LangGraph orchestration but the data contracts stay stable.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: Application state

**Files:**
- Create: `xs_abi/app/state.py`
- Create: `tests/test_app_state.py`

- [ ] **Step 1: Write failing test**

`tests/test_app_state.py`:

```python
from __future__ import annotations

from xs_abi.app.api import AgentStep, QueryResult
from xs_abi.app.state import AppState


def test_initial_state_is_empty():
    s = AppState()
    assert s.current_query == ""
    assert s.history == []
    assert s.agent_steps == []
    assert s.result is None
    assert s.is_loading is False


def test_set_query_starts_loading():
    s = AppState()
    s.start_query("消费贷 M3+")
    assert s.current_query == "消费贷 M3+"
    assert s.is_loading is True
    assert s.agent_steps == []
    assert s.result is None


def test_append_agent_step():
    s = AppState()
    s.start_query("x")
    step = AgentStep("Planner", 100, "success", "ok")
    s.append_agent_step(step)
    assert len(s.agent_steps) == 1
    assert s.agent_steps[0].name == "Planner"


def test_finish_query_clears_loading_and_appends_history():
    s = AppState()
    s.start_query("x")
    s.append_agent_step(AgentStep("a", 1, "success", "ok"))
    result = QueryResult(
        metric="m", path="A", certified=True,
        columns=["c"], rows=[[1]], sql="...", chart_type="kpi", duration_ms=100,
    )
    s.finish_query(result)
    assert s.is_loading is False
    assert s.result == result
    assert s.history[-1] == "x"


def test_history_capped_at_5():
    s = AppState()
    for i in range(7):
        s.start_query(f"q{i}")
        s.finish_query(QueryResult(
            metric="m", path="A", certified=True,
            columns=[], rows=[], sql="", chart_type="kpi", duration_ms=0,
        ))
    assert len(s.history) == 5
    assert "q6" in s.history
    assert "q0" not in s.history
```

- [ ] **Step 2: Run, verify fail**

```bash
pytest tests/test_app_state.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement**

`xs_abi/app/state.py`:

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

    def start_query(self, query: str) -> None:
        self.current_query = query
        self.agent_steps = []
        self.result = None
        self.is_loading = True
        self.expanded_step = None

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
        # Phase 3 加 failure_state 字段
```

- [ ] **Step 4: Run, verify pass**

```bash
pytest tests/test_app_state.py -v
```

Expected: 5 tests pass.

- [ ] **Step 5: Commit**

```bash
git add xs_abi/app/state.py tests/test_app_state.py
git commit -m "feat(app): add reactive AppState with query lifecycle

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 5: Empty state component

**Files:**
- Create: `xs_abi/app/components/empty_state.py`

(NiceGUI components are pure UI — no easy unit test. Verify visually in Task 13's smoke test.)

- [ ] **Step 1: Implement empty state**

`xs_abi/app/components/empty_state.py`:

```python
"""初始空态：用户还没问任何问题."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.theme import COLORS


def empty_state(on_submit: Callable[[str], None]) -> None:
    """渲染初始空态. on_submit(query_text) 由父组件提供."""
    with ui.column().classes("w-full h-full items-center justify-center gap-3").style(
        f"background: {COLORS['bg_alt']};"
    ):
        ui.icon("chat", size="48px").style(f"color: {COLORS['text_dim2']};")
        ui.label("问点什么？").style(
            f"font-size: 16px; font-weight: 500; color: {COLORS['text']};"
        )
        ui.label("用自然语言查 12 张银行表，30 个指标").style(
            f"font-size: 12px; color: {COLORS['text_dim']};"
        )

        # 输入框
        input_box = (
            ui.input(placeholder="例如：消费贷 M3+ 趋势按月看")
            .props("outlined dense autofocus")
            .style("width: 480px; margin-top: 12px;")
            .on("keydown.enter", lambda e: _submit(input_box, on_submit))
        )

        # 推荐 chip 行
        with ui.row().classes("gap-2 mt-3"):
            for label in [
                "📊 消费贷 M3+ 趋势",
                "💰 在贷余额",
                "✅ 审批通过率",
            ]:
                (
                    ui.chip(label, color="white")
                    .props("outline clickable")
                    .style(f"border-color: {COLORS['border']};")
                    .on("click", lambda l=label: on_submit(l))
                )


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""
```

- [ ] **Step 2: Quick syntax check (no test runner needed)**

```bash
python -c "from xs_abi.app.components.empty_state import empty_state; print('OK')"
```

Expected: prints `OK`.

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/empty_state.py
git commit -m "feat(app): add empty_state component

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: Result table component (AG-Grid wrapper)

**Files:**
- Create: `xs_abi/app/components/result_table.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/result_table.py`:

```python
"""AG-Grid 数据表（NiceGUI ui.aggrid 包装）."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.api import QueryResult
from xs_abi.app.theme import COLORS, density


def result_table(result: QueryResult) -> None:
    """渲染数据表. 数字列右对齐 + tabular-nums."""
    if not result.rows:
        ui.label("（空结果）").style(f"color: {COLORS['text_dim']};")
        return

    column_defs = []
    for i, col in enumerate(result.columns):
        is_numeric = result.rows and isinstance(result.rows[0][i], (int, float))
        col_def = {
            "headerName": col,
            "field": col,
            "sortable": True,
            "resizable": True,
        }
        if is_numeric:
            col_def["type"] = "numericColumn"
            col_def["cellStyle"] = {"font-variant-numeric": "tabular-nums",
                                    "text-align": "right"}
            col_def["valueFormatter"] = "params.value == null ? '' : params.value.toFixed(4)"
        column_defs.append(col_def)

    row_data = [
        {col: row[i] for i, col in enumerate(result.columns)}
        for row in result.rows
    ]

    ui.aggrid({
        "columnDefs": column_defs,
        "rowData": row_data,
        "rowHeight": density["row_height"],
        "headerHeight": density["row_height"] + 4,
        "domLayout": "autoHeight",
    }).classes("w-full").style("font-size: 12px;")
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.result_table import result_table; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/result_table.py
git commit -m "feat(app): add AG-Grid result_table component

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 7: Result chart component (ECharts + Viz Picker)

**Files:**
- Create: `xs_abi/app/components/result_chart.py`
- Create: `tests/test_app_chart_picker.py`

- [ ] **Step 1: Write failing test for Viz Picker rules**

`tests/test_app_chart_picker.py`:

```python
from __future__ import annotations

from xs_abi.app.components.result_chart import build_echart_option


def test_kpi_for_single_value():
    opt = build_echart_option(
        columns=["m3_rate"], rows=[[0.0231]], chart_type="kpi"
    )
    # KPI 用 graphic text 显示，option 至少应包含 graphic
    assert "graphic" in opt or "title" in opt


def test_line_for_time_series():
    opt = build_echart_option(
        columns=["month", "rate"],
        rows=[["2026-04", 0.023], ["2026-05", 0.025], ["2026-06", 0.027]],
        chart_type="line",
    )
    assert opt["xAxis"]["type"] == "category"
    assert opt["series"][0]["type"] == "line"
    assert len(opt["series"][0]["data"]) == 3


def test_bar_for_categorical():
    opt = build_echart_option(
        columns=["channel", "amount"],
        rows=[["app", 100], ["branch", 80], ["third_party", 60]],
        chart_type="bar",
    )
    assert opt["series"][0]["type"] == "bar"


def test_table_fallback():
    """chart_type='table' 应返回特殊标记表示不画图."""
    opt = build_echart_option(
        columns=["a", "b"], rows=[[1, 2]], chart_type="table",
    )
    assert opt == {} or opt.get("_skip", False)
```

- [ ] **Step 2: Run, verify fail**

```bash
pytest tests/test_app_chart_picker.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement**

`xs_abi/app/components/result_chart.py`:

```python
"""ECharts 图表 + Viz Picker 规则.

Phase 2 支持 4 种图：kpi / line / bar / table（兜底降级）.
ECharts option 是 dict，NiceGUI 的 ui.echart 直接接受.
"""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.api import QueryResult
from xs_abi.app.theme import COLORS


def build_echart_option(
    columns: list[str], rows: list[list], chart_type: str,
) -> dict[str, Any]:
    """构造 ECharts option dict. 见前端 spec §5.2 Viz Picker 规则."""
    if chart_type == "table":
        return {"_skip": True}

    if chart_type == "kpi":
        if rows and len(rows[0]) >= 1:
            value = rows[0][0]
            text = _format_value(value)
        else:
            text = "—"
        return {
            "graphic": [{
                "type": "text",
                "left": "center",
                "top": "middle",
                "style": {
                    "text": text,
                    "fontSize": 48,
                    "fontWeight": "bold",
                    "fill": COLORS["primary"],
                },
            }],
        }

    if chart_type == "line":
        x_data = [str(row[0]) for row in rows]
        y_data = [row[1] if len(row) > 1 else None for row in rows]
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "line",
                "data": y_data,
                "smooth": False,
                "lineStyle": {"color": COLORS["primary"]},
                "itemStyle": {"color": COLORS["primary"]},
            }],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }

    if chart_type == "bar":
        x_data = [str(row[0]) for row in rows]
        y_data = [row[1] if len(row) > 1 else None for row in rows]
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "bar",
                "data": y_data,
                "itemStyle": {"color": COLORS["primary"]},
            }],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }

    return {"_skip": True}


def result_chart(result: QueryResult) -> None:
    """根据 result.chart_type 渲染."""
    option = build_echart_option(result.columns, result.rows, result.chart_type)
    if option.get("_skip"):
        ui.label("（数据不适合图表展示，请看上方表格）").style(
            f"color: {COLORS['text_dim']};"
        )
        return
    ui.echart(option).classes("w-full").style("height: 240px;")


def _format_value(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        if 0 < v < 1:
            return f"{v * 100:.2f}%"
        return f"{v:,.2f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_app_chart_picker.py -v
```

Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
git add xs_abi/app/components/result_chart.py tests/test_app_chart_picker.py
git commit -m "feat(app): add ECharts result_chart with KPI/line/bar/table picker rules

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 8: Result SQL component

**Files:**
- Create: `xs_abi/app/components/result_sql.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/result_sql.py`:

```python
"""SQL 高亮显示. NiceGUI 的 ui.code 已自带 highlight.js."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.api import QueryResult
from xs_abi.app.theme import COLORS


def result_sql(result: QueryResult) -> None:
    """显示生成的 SQL + 路径徽标 + 复制按钮."""
    with ui.row().classes("w-full items-center gap-2 mb-2"):
        path_label = "A 路径 · 治理指标" if result.path == "A" else "C 路径 · 自由生成"
        path_color = COLORS["success"] if result.path == "A" else COLORS["warning"]
        (
            ui.label(path_label)
            .style(
                f"font-size: 11px; padding: 2px 8px; border-radius: 4px; "
                f"color: white; background: {path_color};"
            )
        )
        ui.space()
        (
            ui.button("📋 复制", on_click=lambda: ui.run_javascript(
                f'navigator.clipboard.writeText({result.sql!r})'
            ))
            .props("flat dense")
            .style("font-size: 11px;")
        )

    ui.code(result.sql, language="sql").classes("w-full").style(
        "font-size: 11px; max-height: 320px; overflow: auto;"
    )
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.result_sql import result_sql; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/result_sql.py
git commit -m "feat(app): add result_sql component with path badge + copy button

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 9: Agent step component (folded)

**Files:**
- Create: `xs_abi/app/components/agent_step.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/agent_step.py`:

```python
"""单个 Agent 步骤卡（Phase 2 仅折叠态）."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.api import AgentStep
from xs_abi.app.theme import COLORS


_STATUS_COLOR: dict[str, str] = {
    "success": COLORS["success"],
    "running": COLORS["primary"],
    "pending": COLORS["text_dim2"],
    "failed": COLORS["error"],
}


def agent_step_card(step: AgentStep, index: int) -> None:
    """折叠态：状态圆点 + 编号·名 + 摘要 + 耗时."""
    color = _STATUS_COLOR.get(step.status, COLORS["text_dim2"])
    with ui.row().classes("w-full items-start gap-2 py-1"):
        # 状态圆点
        ui.html(
            f'<div style="width: 10px; height: 10px; border-radius: 50%; '
            f'background: {color}; margin-top: 5px; flex-shrink: 0;"></div>'
        )
        with ui.column().classes("flex-1 gap-0"):
            with ui.row().classes("w-full justify-between items-baseline"):
                (
                    ui.label(f"{index} · {step.name}")
                    .style(f"font-size: 12px; font-weight: 500; color: {COLORS['text']};")
                )
                (
                    ui.label(f"{step.duration_ms}ms")
                    .style(f"font-size: 10px; color: {COLORS['text_dim']};")
                )
            (
                ui.label(step.summary)
                .style(f"font-size: 11px; color: {COLORS['text_dim']};")
            )
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.agent_step import agent_step_card; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/agent_step.py
git commit -m "feat(app): add folded agent_step_card component

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 10: Left sidebar

**Files:**
- Create: `xs_abi/app/components/sidebar_left.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/sidebar_left.py`:

```python
"""左侧栏：指标树 + 对话历史 + 输入框."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.api import get_metric_tree
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS, density


def sidebar_left(state: AppState, on_submit: Callable[[str], None]) -> None:
    """渲染左侧 240px 栏."""
    tree_data = get_metric_tree()

    with ui.column().classes("h-full p-3 gap-2 overflow-auto").style(
        f"width: {density['sidebar_left']}px; "
        f"background: {COLORS['bg_alt']}; "
        f"border-right: 1px solid {COLORS['border']};"
    ):
        # 指标树
        (
            ui.label("📊 指标树")
            .style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['text_dim']}; "
                f"text-transform: uppercase; margin-bottom: 4px;"
            )
        )
        for domain in tree_data:
            with ui.expansion(domain["label"], value=True).classes("w-full").props("dense"):
                for metric in domain["metrics"]:
                    label = metric["label"] + (" ✓" if metric["certified"] else "")
                    (
                        ui.button(
                            label,
                            on_click=lambda m=metric: on_submit(m["label"]),
                        )
                        .props("flat dense align=left")
                        .classes("w-full")
                        .style(
                            f"font-size: 11px; color: {COLORS['text']}; "
                            f"justify-content: flex-start;"
                        )
                    )

        # 对话历史
        if state.history:
            (
                ui.label("💬 最近问过")
                .style(
                    f"font-size: 11px; font-weight: 600; "
                    f"color: {COLORS['text_dim']}; "
                    f"text-transform: uppercase; margin-top: 12px; margin-bottom: 4px;"
                )
            )
            for h in reversed(state.history):
                (
                    ui.button(h, on_click=lambda q=h: on_submit(q))
                    .props("flat dense align=left")
                    .classes("w-full")
                    .style(
                        f"font-size: 11px; color: {COLORS['text_dim']}; "
                        f"justify-content: flex-start;"
                    )
                )

        # 底部输入框
        ui.space()
        with ui.row().classes("w-full mt-2"):
            input_box = (
                ui.input(placeholder="问点什么... (Enter 提交)")
                .props("outlined dense")
                .classes("w-full")
                .style("font-size: 12px;")
            )
            input_box.on("keydown.enter", lambda: _submit(input_box, on_submit))


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.sidebar_left import sidebar_left; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/sidebar_left.py
git commit -m "feat(app): add left sidebar with metric tree + history + input

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 11: Right sidebar (agent trace drawer)

**Files:**
- Create: `xs_abi/app/components/sidebar_right.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/sidebar_right.py`:

```python
"""右侧 Agent 轨迹抽屉（Phase 2 仅折叠态时间线）."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.agent_step import agent_step_card
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS, density


def sidebar_right(state: AppState) -> None:
    """渲染右侧 320px 抽屉."""
    with ui.column().classes("h-full p-3 gap-1 overflow-auto").style(
        f"width: {density['sidebar_right']}px; "
        f"background: {COLORS['bg_alt']}; "
        f"border-left: 1px solid {COLORS['border']};"
    ):
        # 顶栏
        with ui.row().classes("w-full justify-between items-center mb-3"):
            (
                ui.label("🔍 AGENT 轨迹")
                .style(
                    f"font-size: 11px; font-weight: 600; "
                    f"color: {COLORS['text_dim']}; text-transform: uppercase;"
                )
            )
            if state.result:
                (
                    ui.label(
                        f"{state.result.duration_ms}ms · {len(state.agent_steps)} 步"
                    )
                    .style(f"font-size: 10px; color: {COLORS['text_dim']};")
                )

        # 时间线
        if not state.agent_steps:
            (
                ui.label("等待提问...")
                .style(f"font-size: 11px; color: {COLORS['text_dim2']};")
            )
        else:
            for i, step in enumerate(state.agent_steps, start=1):
                agent_step_card(step, index=i)
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.sidebar_right import sidebar_right; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/sidebar_right.py
git commit -m "feat(app): add right sidebar drawer with folded agent timeline

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 12: Result view (Tab container)

**Files:**
- Create: `xs_abi/app/components/result_view.py`

- [ ] **Step 1: Implement**

`xs_abi/app/components/result_view.py`:

```python
"""主区 Tab 容器：表格 / 图表 / SQL."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.result_chart import result_chart
from xs_abi.app.components.result_sql import result_sql
from xs_abi.app.components.result_table import result_table
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def result_view(state: AppState) -> None:
    """渲染主区结果（仅在 state.result 存在时调用）."""
    result = state.result
    if result is None:
        return

    # 顶部：用户提问 + 命中徽标
    with ui.column().classes("w-full p-4 gap-2").style(
        f"background: {COLORS['bg']}; border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.label("用户提问").style(
            f"font-size: 11px; color: {COLORS['text_dim']};"
        )
        ui.label(state.current_query).style(
            f"font-size: 14px; color: {COLORS['text']};"
        )
        if result.certified:
            (
                ui.label(f"✓ 命中治理指标 · {result.metric} · certified")
                .style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['success_bg']}; color: {COLORS['success']}; "
                    f"width: fit-content;"
                )
            )
        else:
            (
                ui.label("⚠️ C 路径 · 仅供参考")
                .style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['warning_bg']}; color: {COLORS['warning']}; "
                    f"width: fit-content;"
                )
            )

    # Tab 切换
    with ui.tabs().classes("w-full") as tabs:
        tab_table = ui.tab("📊 数据表格")
        tab_chart = ui.tab("📈 图表")
        tab_sql = ui.tab("📝 SQL")

    with ui.tab_panels(tabs, value=tab_table).classes("w-full p-4 flex-1"):
        with ui.tab_panel(tab_table):
            result_table(result)
        with ui.tab_panel(tab_chart):
            result_chart(result)
        with ui.tab_panel(tab_sql):
            result_sql(result)
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.components.result_view import result_view; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/components/result_view.py
git commit -m "feat(app): add result_view Tab container (table/chart/SQL)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 13: Main entry + ui.run

**Files:**
- Create: `xs_abi/app/main.py`

- [ ] **Step 1: Implement**

`xs_abi/app/main.py`:

```python
"""NiceGUI 主入口. 三栏布局 + 反应式状态绑定."""
from __future__ import annotations

import asyncio
from pathlib import Path

from nicegui import ui

from xs_abi.app.api import StateUpdate, run_query
from xs_abi.app.components.empty_state import empty_state
from xs_abi.app.components.result_view import result_view
from xs_abi.app.components.sidebar_left import sidebar_left
from xs_abi.app.components.sidebar_right import sidebar_right
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


# 全局状态（NiceGUI 单页应用，每个浏览器 tab 独立）
def _build_page() -> None:
    state = AppState()
    db_path = Path("duckdb/xs_abi.duckdb")

    async def handle_submit(query: str) -> None:
        state.start_query(query)
        _refresh()
        async for update in run_query(query, db_path=db_path):
            if update.kind == "agent_completed":
                state.append_agent_step(update.payload)
                _refresh()
            elif update.kind == "final_result":
                state.finish_query(update.payload)
                _refresh()

    def on_submit(query: str) -> None:
        asyncio.create_task(handle_submit(query))

    main_container = ui.row().classes("w-screen h-screen gap-0").style(
        f"background: {COLORS['bg']}; overflow: hidden;"
    )

    def _refresh() -> None:
        """重新渲染整个页面（Phase 2 简化做法）."""
        main_container.clear()
        with main_container:
            sidebar_left(state, on_submit)
            with ui.column().classes("flex-1 h-full overflow-auto").style(
                "min-width: 0;"  # critical for flex children to shrink
            ):
                if state.is_loading:
                    with ui.column().classes("w-full h-full items-center justify-center gap-2"):
                        ui.spinner(size="32px")
                        ui.label("正在生成...").style(
                            f"font-size: 13px; color: {COLORS['text_dim']};"
                        )
                elif state.result is not None:
                    result_view(state)
                else:
                    empty_state(on_submit)
            sidebar_right(state)

    _refresh()


@ui.page("/")
def index() -> None:
    _build_page()


def run(host: str = "127.0.0.1", port: int = 8080, reload: bool = False) -> None:
    ui.run(host=host, port=port, title="XS_ABI 智能问数", reload=reload, show=False)
```

- [ ] **Step 2: Syntax check**

```bash
python -c "from xs_abi.app.main import run; print('OK')"
```

Expected: prints `OK` (means imports work).

- [ ] **Step 3: Commit**

```bash
git add xs_abi/app/main.py
git commit -m "feat(app): add main.py with 3-column layout + reactive query flow

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 14: Add `xs-abi web` CLI command

**Files:**
- Modify: `xs_abi/cli.py`

- [ ] **Step 1: Add web command**

Edit `xs_abi/cli.py` and add a new command at the top level (alongside `schema_app` and `data_app`):

```python
@app.command("web")
def web(
    host: str = typer.Option("127.0.0.1", help="监听地址"),
    port: int = typer.Option(8080, help="端口"),
    reload: bool = typer.Option(False, help="开发模式自动重载"),
) -> None:
    """启动 NiceGUI 前端服务."""
    typer.secho(f"启动 NiceGUI: http://{host}:{port}", fg=typer.colors.GREEN)
    from xs_abi.app.main import run
    run(host=host, port=port, reload=reload)
```

Make sure this is registered on `app` (the top-level Typer), not `data_app`. The `web` command lives at the same level as `schema` and `data` subgroups.

- [ ] **Step 2: Smoke test (start + curl + kill)**

```bash
cd /Volumes/Macmini_exp/XS_ABI
source .venv/bin/activate
# 确保 duckdb 已建好
xs-abi data build 2>/dev/null || true

# 后台启动 web，等几秒，curl 主页，然后杀掉
xs-abi web --port 8080 &
WEB_PID=$!
sleep 4
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:8080/
kill $WEB_PID 2>/dev/null
wait $WEB_PID 2>/dev/null
```

Expected: `HTTP 200`

- [ ] **Step 3: Commit**

```bash
git add xs_abi/cli.py
git commit -m "feat(cli): add 'xs-abi web' command to start NiceGUI server

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 15: E2E smoke test (NiceGUI testing harness)

**Files:**
- Create: `tests/test_app_e2e.py`

- [ ] **Step 1: Write E2E test**

`tests/test_app_e2e.py`:

```python
"""E2E smoke test using NiceGUI's User testing harness.

确认核心闭环：打开 → 看到空态 → 点推荐 chip → 看到结果.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from nicegui.testing import User

from xs_abi.app.main import index


@pytest.fixture(scope="session", autouse=True)
def _ensure_db():
    """E2E 测试需要真实 DuckDB 文件存在."""
    from xs_abi.data.build import build
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        build(Path("semantic/config/seed.yml"), db_path, seed=42)


async def test_initial_page_shows_empty_state(user: User):
    """打开页面应看到空态提示."""
    await user.open("/")
    await user.should_see("问点什么？")


async def test_clicking_recommended_chip_runs_query(user: User):
    """点推荐 chip → 应看到结果."""
    await user.open("/")
    await user.should_see("📊 消费贷 M3+ 趋势")
    user.find("📊 消费贷 M3+ 趋势").click()
    # 等待结果（最多 5s）
    await user.should_see("命中治理指标", timeout=5)
    await user.should_see("overdue_rate_m3", timeout=5)
```

- [ ] **Step 2: Run test**

```bash
pytest tests/test_app_e2e.py -v
```

Expected: 2 tests pass.

If NiceGUI's `User` API differs slightly in your installed version, adjust according to that version's docs (`https://nicegui.io/documentation/user`). The core flow stays the same.

- [ ] **Step 3: Commit**

```bash
git add tests/test_app_e2e.py
git commit -m "test(app): add NiceGUI User E2E for empty state + recommended chip flow

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 16: Manual UAT + screenshot

**Files:**
- Modify: `README.md` (add Phase 2 section)

- [ ] **Step 1: Manual smoke test**

Run:

```bash
cd /Volumes/Macmini_exp/XS_ABI
source .venv/bin/activate
xs-abi data build  # 确保数据最新
xs-abi web
```

Open `http://127.0.0.1:8080` in a browser. Verify:

1. 三栏布局正常（左 240 / 主区 / 右 320）
2. 看到空态：💬 + "问点什么？" + 输入框 + 3 个推荐 chip
3. 点击 "📊 消费贷 M3+ 趋势"
4. ~1-2s 后主区显示数据表 + Tab 切换可看图表/SQL
5. 右侧抽屉显示 7 步 agent 时间线，全部绿色 ✓
6. 切到"📈 图表" Tab 应看到折线图
7. 切到"📝 SQL" Tab 应看到高亮 SQL + 路径徽标
8. 输入框敲新问题"在贷余额"应得到 KPI 卡片
9. 不在预设里的问题（如"奇怪的问题"）应得到 C 路径警示

- [ ] **Step 2: Update README with Phase 2 section**

Append to `README.md` (before "## 项目结构" section if exists, otherwise at end):

```markdown
## Phase 2 前端 (PoC)

启动 NiceGUI 前端：

```bash
xs-abi web                    # 默认 127.0.0.1:8080
xs-abi web --host 0.0.0.0     # 局域网内可访问
```

**支持的查询模式（Phase 2 mock）：**
- `消费贷 M3+ 趋势` → 折线图
- `在贷余额` → KPI 卡片
- `审批通过率` → KPI 卡片
- 其他问题 → C 路径示意（兜底显示行数）

**功能范围：**
- ✓ 三栏布局（指标树 / 主区 / Agent 轨迹）
- ✓ 空态 + A 路径成功结果
- ✓ AG-Grid 数据表 + ECharts 图表 + SQL 高亮
- ✓ 7 步 Agent 折叠时间线
- ✗ Clarifier 反问（Phase 3）
- ✗ 失败状态 / 重试可视化（Phase 3）
- ✗ Agent 步骤展开详情（Phase 3）
- ✗ 反馈闭环 / 历史持久化（Phase 5）
- ✗ 真实 LangGraph 编排（Phase 3，目前是 mock）
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: add Phase 2 frontend section to README

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Phase 2 验收清单

- [ ] `pytest` 全绿，新增 ~16 个测试（theme 4 + api 6 + state 5 + chart 4 + e2e 2）
- [ ] `xs-abi web` 启动成功，浏览器三栏布局正常
- [ ] 3 类预设问题全部能从空态点击 → 看到结果
- [ ] 数据表/图表/SQL 三个 Tab 切换正常
- [ ] 右侧轨迹显示 7 个 agent，全部绿色完成
- [ ] 不在预设的问题降级到 C 路径
- [ ] 全套 113 个 Phase 1 测试仍通过

## Phase 3 预告

Phase 3（前端进阶 + 真实 LangGraph）将实现：
- 4 种额外状态（loading 实时跳动、Clarifier 反问、C 路径警告、失败）
- Agent 步骤展开详情（输入/输出/SQL/引用 chip）
- 真实 LangGraph 9 agent 编排替换 mock
- 向量库 + 术语库（指标语义召回）
- Validator 4 层校验 + Refiner 3 轮重试
- Phase 2 完成后再写 plan
