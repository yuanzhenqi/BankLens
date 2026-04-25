# XS_ABI Phase 3 (Real LLM + LangGraph) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 Phase 2 的 mock 后端（regex 模式 + canned 轨迹）替换为真实 LLM 驱动的 4 agent + LangGraph 编排，前端契约零改动。

**Architecture:** OpenAI 兼容 LLM 客户端（env 配置）+ bge-m3 本地 embedding + ChromaDB 向量库 + LangGraph state machine（Planner → Entity Linker → SQL Composer A/C → Executor → Viz Picker），通过 `astream_events` 把 agent 进度转换成现有 `StateUpdate` 契约喂前端。A 路径走 Phase 1 的 `metric_sql.py` 模板（不调 LLM，100% 准确）；C 路径调 LLM 自由生成 + hardcoded few-shot。Validator/Refiner/Clarifier 留 Phase 4。

**Tech Stack:** `openai>=1.0`（OpenAI 兼容协议）, `langgraph>=0.2`, `chromadb>=0.5`, `sentence-transformers>=3.0`（bge-m3）, `jinja2>=3.1`, `sqlglot>=25`（轻量语法 parse）, `vcrpy>=6` + `pytest-vcr`（API 录像）。

**Out of Scope（Phase 4 处理）：** Validator 4 层校验 / Refiner retry / Clarifier 反问 / Critic / Value Linker 独立 agent / Golden SQL 库分层检索 / Benchmark 评测。

**验收标准:**
- `pytest` 全绿（mock LLM）≥ 130 个 + Phase 1/2 已有 136 不破
- `@pytest.mark.llm_real` 5 个 vcr cassette 重放通过
- `xs-abi web` 启动后浏览器输入"今年三月份消费贷不良率"看到真实 7 步 agent 进度（真实耗时 / 真实 prompt / 真实输出）
- 10 题 UAT 中 ≥ 7 题 A 路径 SQL 100% 正确

---

## File Structure

```
xs_abi/
├── pyproject.toml                  # MODIFY: 加 langgraph/openai/chromadb/sentence-transformers/jinja2/sqlglot/vcrpy
├── llm/                            # NEW: LLM 客户端层
│   ├── __init__.py
│   ├── base.py                     # LLMClient Protocol + 工厂
│   ├── openai_compat.py            # OpenAI SDK 包装 + JSON mode + retry
│   ├── embedding.py                # bge-m3 单例
│   ├── vector_store.py             # ChromaDB 包装 + index_semantic_layer
│   └── mock.py                     # MockLLMClient + MockEmbedder
├── agents/                         # NEW: agent + 编排
│   ├── __init__.py
│   ├── state.py                    # ParsedIntent / LinkedMetric / QueryState
│   ├── prompts.py                  # render_prompt(name, **vars) Jinja2 加载器
│   ├── planner.py                  # plan(query, llm) -> ParsedIntent
│   ├── entity_linker.py            # link(intent, vector_store, llm) -> (LinkedMetric[], path)
│   ├── sql_composer.py             # compose_a / compose_c
│   ├── viz_picker.py               # pick_viz(columns, rows, query, llm?)
│   ├── orchestrator.py             # LangGraph state machine + run_graph()
│   └── prompts/                    # Jinja2 .j2 模板
│       ├── _system_base.j2
│       ├── planner.j2
│       ├── entity_linker.j2
│       ├── sql_composer_c.j2
│       └── viz_picker.j2
└── app/
    └── api.py                      # MODIFY: run_query 改调 orchestrator.run_graph

tests/
├── test_llm_base.py                # NEW
├── test_llm_openai_compat.py       # NEW（vcr 重放）
├── test_llm_embedding.py           # NEW（@pytest.mark.slow）
├── test_llm_vector_store.py        # NEW
├── test_llm_mock.py                # NEW
├── test_agents_state.py            # NEW
├── test_agents_prompts.py          # NEW
├── test_agents_planner.py          # NEW
├── test_agents_entity_linker.py    # NEW
├── test_agents_sql_composer.py     # NEW
├── test_agents_viz_picker.py       # NEW
├── test_agents_orchestrator.py     # NEW
├── test_app_api_phase3.py          # NEW（migration 检查）
├── cassettes/                      # NEW: vcr 录像
│   └── *.yaml
└── conftest.py                     # MODIFY: 加 mock_llm fixture

.env.example                        # MODIFY: 补 LLM_TIMEOUT/EMBEDDING_DEVICE 等
.gitignore                          # MODIFY: data/chroma/ + ~/.cache 提醒
README.md                           # MODIFY: Phase 3 启动 + 离线模型说明
```

---

## Task 0: Phase 3 依赖与环境

**Files:**
- Modify: `pyproject.toml`
- Modify: `.env.example`
- Modify: `.gitignore`

- [ ] **Step 1: 加 Phase 3 运行时依赖到 pyproject.toml**

修改 `pyproject.toml` 的 `[project] dependencies`，在末尾追加（保留已有 9 项不动）：

```toml
[project]
name = "xs-abi"
version = "0.1.0"
description = "银行消金智能问数系统"
requires-python = ">=3.11"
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
    "openai>=1.40.0",
    "langgraph>=0.2.0",
    "chromadb>=0.5.0",
    "sentence-transformers>=3.0.0",
    "jinja2>=3.1.0",
    "sqlglot>=25.0.0",
]
```

`[project.optional-dependencies] dev` 追加 vcr：

```toml
[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.6.5",
    "vcrpy>=6.0.0",
    "pytest-vcr>=1.0.2",
]
```

- [ ] **Step 2: 安装新依赖**

Run:
```bash
COPYFILE_DISABLE=1 UV_LINK_MODE=copy pip install -e '.[dev]'
```
Expected: 无报错，`pip show langgraph openai chromadb sentence-transformers jinja2 sqlglot vcrpy` 都返回版本。

> **Note:** 项目位于外置 APFS 卷 `/Volumes/Macmini_exp/`，必须前置 `COPYFILE_DISABLE=1 UV_LINK_MODE=copy` 否则 wheel RECORD 校验会失败（macOS `._*` 资源派生文件污染）。

- [ ] **Step 3: 更新 `.env.example`**

整个文件覆盖为：

```bash
# LLM (OpenAI 兼容协议)
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxx
LLM_MODEL=deepseek-chat
LLM_TIMEOUT=30
LLM_MAX_RETRIES=2

# Embedding（本地 bge-m3）
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu

# Paths
DUCKDB_PATH=duckdb/xs_abi.duckdb
SEMANTIC_MODELS_DIR=semantic/models
CHROMA_DIR=data/chroma
```

- [ ] **Step 4: 更新 `.gitignore`**

在末尾追加（如果文件不存在就创建）：

```
data/chroma/
.cache/
*.cassette.yaml.tmp
```

- [ ] **Step 5: 提交**

```bash
git add pyproject.toml .env.example .gitignore
git commit -m "chore(phase3): add LLM/LangGraph/ChromaDB dependencies"
```

---

## Task 1: LLM Protocol 与共享 Pydantic schema

**Files:**
- Create: `xs_abi/llm/__init__.py`
- Create: `xs_abi/llm/base.py`
- Create: `tests/test_llm_base.py`

- [ ] **Step 1: 写失败的测试 `tests/test_llm_base.py`**

```python
"""LLMClient Protocol contract."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMClient, LLMError


class _Sample(BaseModel):
    name: str
    score: float


def test_llm_client_is_protocol():
    # Protocol classes 不能直接实例化，但 issubclass-style 鸭子类型可以验
    class Fake:
        async def complete_json(self, system, user, schema, temperature=0.0):
            return schema(name="x", score=1.0)

        async def complete_text(self, system, user, temperature=0.7):
            return "ok"

    fake: LLMClient = Fake()
    assert hasattr(fake, "complete_json")
    assert hasattr(fake, "complete_text")


def test_llm_error_has_message_and_attempt():
    err = LLMError("schema validation failed", attempt=2)
    assert err.attempt == 2
    assert "schema validation failed" in str(err)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_llm_base.py -v`
Expected: FAIL（`xs_abi.llm.base` 不存在）。

- [ ] **Step 3: 写 `xs_abi/llm/__init__.py`**

```python
"""LLM 客户端层（Phase 3）."""
```

- [ ] **Step 4: 写 `xs_abi/llm/base.py`**

```python
"""LLMClient Protocol + factory + error types."""
from __future__ import annotations

import os
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """LLM 调用失败（网络 / schema / 超时等）."""

    def __init__(self, message: str, attempt: int = 0) -> None:
        super().__init__(message)
        self.attempt = attempt


@runtime_checkable
class LLMClient(Protocol):
    """LLM 客户端协议 — JSON mode 与自由文本两条路径."""

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        """以 JSON mode 返回 Pydantic schema 实例（失败抛 LLMError）."""
        ...

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        """返回自由文本（少量场景用，例如 viz 兜底）."""
        ...


def get_llm_client() -> LLMClient:
    """从环境变量构造默认实例（OpenAI 兼容协议）.

    若 LLM_API_KEY 未设置抛 RuntimeError；测试请用 monkeypatch 替换本函数.
    """
    if not os.environ.get("LLM_API_KEY"):
        raise RuntimeError(
            "LLM_API_KEY not set. 在 .env 配置或测试用 monkeypatch 替换 get_llm_client()."
        )
    from xs_abi.llm.openai_compat import OpenAICompatClient

    return OpenAICompatClient(
        base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.environ["LLM_API_KEY"],
        model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        timeout=float(os.environ.get("LLM_TIMEOUT", "30")),
        max_retries=int(os.environ.get("LLM_MAX_RETRIES", "2")),
    )
```

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_llm_base.py -v`
Expected: PASS（2/2）。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/llm/__init__.py xs_abi/llm/base.py tests/test_llm_base.py
git commit -m "feat(llm): add LLMClient Protocol and factory"
```

---

## Task 2: OpenAI 兼容客户端（JSON mode + retry）

**Files:**
- Create: `xs_abi/llm/openai_compat.py`
- Create: `tests/test_llm_openai_compat.py`

- [ ] **Step 1: 写失败的测试 `tests/test_llm_openai_compat.py`**

```python
"""OpenAICompatClient — JSON mode + schema retry."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMError
from xs_abi.llm.openai_compat import OpenAICompatClient


class _Schema(BaseModel):
    metric: str
    confidence: float


@pytest.fixture
def client():
    return OpenAICompatClient(
        base_url="https://fake/v1",
        api_key="sk-test",
        model="fake-model",
        timeout=5.0,
        max_retries=2,
    )


@pytest.mark.asyncio
async def test_complete_json_success_first_try(client):
    fake_response = AsyncMock()
    fake_response.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1","confidence":0.9}'))]
    with patch.object(client._client.chat.completions, "create", AsyncMock(return_value=fake_response)):
        result = await client.complete_json("sys", "user", _Schema)
    assert isinstance(result, _Schema)
    assert result.metric == "m1"
    assert result.confidence == 0.9


@pytest.mark.asyncio
async def test_complete_json_retries_on_bad_schema(client):
    bad = AsyncMock()
    bad.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1"}'))]  # 缺 confidence
    good = AsyncMock()
    good.choices = [AsyncMock(message=AsyncMock(content='{"metric":"m1","confidence":0.5}'))]
    with patch.object(
        client._client.chat.completions,
        "create",
        AsyncMock(side_effect=[bad, good]),
    ) as mock_create:
        result = await client.complete_json("sys", "user", _Schema)
    assert result.confidence == 0.5
    assert mock_create.call_count == 2


@pytest.mark.asyncio
async def test_complete_json_raises_after_max_retries(client):
    bad = AsyncMock()
    bad.choices = [AsyncMock(message=AsyncMock(content="not json at all"))]
    with patch.object(
        client._client.chat.completions,
        "create",
        AsyncMock(return_value=bad),
    ):
        with pytest.raises(LLMError) as exc:
            await client.complete_json("sys", "user", _Schema)
    assert exc.value.attempt >= 2


@pytest.mark.asyncio
async def test_complete_text_returns_string(client):
    fake = AsyncMock()
    fake.choices = [AsyncMock(message=AsyncMock(content="hello"))]
    with patch.object(client._client.chat.completions, "create", AsyncMock(return_value=fake)):
        result = await client.complete_text("sys", "user")
    assert result == "hello"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_llm_openai_compat.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/llm/openai_compat.py`**

```python
"""OpenAI 兼容协议客户端 — JSON mode + Pydantic schema retry."""
from __future__ import annotations

import json
import logging

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from xs_abi.llm.base import LLMClient, LLMError

logger = logging.getLogger(__name__)


class OpenAICompatClient(LLMClient):
    """适配 DeepSeek / Kimi / OpenAI / 内部网关等任何兼容 v1/chat/completions 协议."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self._model = model
        self._max_retries = max_retries

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        last_error: str | None = None
        prompt_user = user
        for attempt in range(self._max_retries):
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt_user},
                ],
                response_format={"type": "json_object"},
                temperature=temperature,
            )
            content = response.choices[0].message.content or ""
            try:
                return schema.model_validate_json(content)
            except ValidationError as e:
                last_error = str(e)
                logger.warning(
                    "LLM JSON schema validation failed (attempt %d): %s", attempt + 1, e
                )
                # 把错误回灌给 LLM，让它自己改正
                prompt_user = (
                    f"{user}\n\n上次返回 `{content}` 不符合 schema，错误: {last_error}\n"
                    f"请严格按 schema 重新生成 JSON."
                )
            except json.JSONDecodeError as e:
                last_error = f"non-JSON content: {content[:200]}"
                logger.warning("LLM returned non-JSON (attempt %d): %s", attempt + 1, e)
                prompt_user = (
                    f"{user}\n\n上次返回不是合法 JSON: `{content[:200]}`\n请只返回 JSON."
                )
        raise LLMError(f"schema validation failed after {self._max_retries} attempts: {last_error}",
                       attempt=self._max_retries)

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
        )
        return response.choices[0].message.content or ""
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_llm_openai_compat.py -v`
Expected: PASS（4/4）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/llm/openai_compat.py tests/test_llm_openai_compat.py
git commit -m "feat(llm): add OpenAI-compat client with JSON mode and schema retry"
```

---

## Task 3: MockLLMClient（测试用）

**Files:**
- Create: `xs_abi/llm/mock.py`
- Create: `tests/test_llm_mock.py`
- Modify: `tests/conftest.py`

- [ ] **Step 1: 写失败的测试 `tests/test_llm_mock.py`**

```python
"""MockLLMClient — 按顺序返回预设响应."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.llm.base import LLMError
from xs_abi.llm.mock import MockEmbedder, MockLLMClient


class _Sample(BaseModel):
    metric: str
    confidence: float


@pytest.mark.asyncio
async def test_mock_returns_responses_in_order():
    client = MockLLMClient(json_responses=[
        _Sample(metric="m1", confidence=0.9),
        _Sample(metric="m2", confidence=0.5),
    ])
    r1 = await client.complete_json("sys", "user1", _Sample)
    r2 = await client.complete_json("sys", "user2", _Sample)
    assert r1.metric == "m1"
    assert r2.metric == "m2"


@pytest.mark.asyncio
async def test_mock_text_responses():
    client = MockLLMClient(text_responses=["hi", "bye"])
    assert await client.complete_text("s", "u") == "hi"
    assert await client.complete_text("s", "u") == "bye"


@pytest.mark.asyncio
async def test_mock_raises_when_exhausted():
    client = MockLLMClient(json_responses=[_Sample(metric="m", confidence=0.5)])
    await client.complete_json("s", "u", _Sample)
    with pytest.raises(LLMError):
        await client.complete_json("s", "u", _Sample)


@pytest.mark.asyncio
async def test_mock_records_calls():
    client = MockLLMClient(json_responses=[_Sample(metric="m", confidence=0.5)])
    await client.complete_json("sys-prompt", "user-prompt", _Sample, temperature=0.2)
    assert len(client.calls) == 1
    assert client.calls[0]["system"] == "sys-prompt"
    assert client.calls[0]["user"] == "user-prompt"
    assert client.calls[0]["temperature"] == 0.2


def test_mock_embedder_returns_deterministic_vectors():
    embedder = MockEmbedder(dim=8)
    v1 = embedder.embed("消费贷")
    v2 = embedder.embed("消费贷")
    v3 = embedder.embed("信用卡")
    assert len(v1) == 8
    assert v1 == v2
    assert v1 != v3
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_llm_mock.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/llm/mock.py`**

```python
"""测试用 mock — LLM client + embedder."""
from __future__ import annotations

import hashlib
import struct
from typing import Any

from pydantic import BaseModel

from xs_abi.llm.base import LLMClient, LLMError


class MockLLMClient(LLMClient):
    """按顺序返回预设响应；记录所有调用便于断言.

    用法:
        mock = MockLLMClient(json_responses=[ParsedIntent(...), LinkedMetric(...)])
        result = await mock.complete_json(...)  # 返第一个
    """

    def __init__(
        self,
        json_responses: list[BaseModel] | None = None,
        text_responses: list[str] | None = None,
    ) -> None:
        self._json_queue = list(json_responses or [])
        self._text_queue = list(text_responses or [])
        self.calls: list[dict[str, Any]] = []

    async def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0.0,
    ) -> BaseModel:
        self.calls.append({
            "kind": "json", "system": system, "user": user,
            "schema": schema.__name__, "temperature": temperature,
        })
        if not self._json_queue:
            raise LLMError("MockLLMClient.json_responses exhausted", attempt=0)
        return self._json_queue.pop(0)

    async def complete_text(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        self.calls.append({
            "kind": "text", "system": system, "user": user, "temperature": temperature,
        })
        if not self._text_queue:
            raise LLMError("MockLLMClient.text_responses exhausted", attempt=0)
        return self._text_queue.pop(0)


class MockEmbedder:
    """用 SHA-256 hash 派生确定性向量；同输入永远同向量，不同输入向量不同."""

    def __init__(self, dim: int = 1024) -> None:
        self._dim = dim

    def embed(self, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # 把 hash 切成 4-byte float，循环用满 dim
        floats: list[float] = []
        i = 0
        while len(floats) < self._dim:
            chunk = h[i % len(h):(i % len(h)) + 4]
            if len(chunk) < 4:
                chunk = chunk + b"\x00" * (4 - len(chunk))
            (val,) = struct.unpack("<I", chunk)
            floats.append((val % 10000) / 10000.0)
            i += 4
        return floats[: self._dim]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]
```

- [ ] **Step 4: 在 `tests/conftest.py` 加 mock_llm fixture**

完整覆盖 `tests/conftest.py`：

```python
"""pytest 共用 fixture."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.llm.mock import MockEmbedder, MockLLMClient


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_duckdb(tmp_path: Path) -> Path:
    return tmp_path / "test.duckdb"


@pytest.fixture
def mock_llm() -> MockLLMClient:
    """空 mock — 测试自己 push 响应."""
    return MockLLMClient()


@pytest.fixture
def mock_embedder() -> MockEmbedder:
    return MockEmbedder(dim=64)  # 64 dim 即可，省时
```

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_llm_mock.py tests/test_llm_base.py tests/test_llm_openai_compat.py -v`
Expected: PASS（11/11）。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/llm/mock.py tests/test_llm_mock.py tests/conftest.py
git commit -m "feat(llm): add MockLLMClient and MockEmbedder for tests"
```

---

## Task 4: Embedding 包装（bge-m3 单例）

**Files:**
- Create: `xs_abi/llm/embedding.py`
- Create: `tests/test_llm_embedding.py`

- [ ] **Step 1: 写失败的测试 `tests/test_llm_embedding.py`**

```python
"""Embedder 包装测试 — 单例 + 离线模型."""
from __future__ import annotations

import pytest

from xs_abi.llm.embedding import Embedder, get_embedder, reset_embedder


@pytest.fixture(autouse=True)
def _reset():
    reset_embedder()
    yield
    reset_embedder()


@pytest.mark.slow
def test_embedder_real_returns_correct_dim():
    """bge-m3 真模型 1024 维（首次会下载约 1.3GB）."""
    embedder = Embedder(model_name="BAAI/bge-m3", device="cpu")
    vec = embedder.embed("消费贷不良率")
    assert len(vec) == 1024
    assert all(isinstance(x, float) for x in vec)


def test_get_embedder_returns_singleton(monkeypatch):
    from xs_abi.llm.mock import MockEmbedder

    monkeypatch.setattr("xs_abi.llm.embedding._instance", None)
    monkeypatch.setattr(
        "xs_abi.llm.embedding._build_embedder",
        lambda: MockEmbedder(dim=8),
    )
    e1 = get_embedder()
    e2 = get_embedder()
    assert e1 is e2


def test_reset_embedder_clears_singleton(monkeypatch):
    from xs_abi.llm.mock import MockEmbedder

    monkeypatch.setattr(
        "xs_abi.llm.embedding._build_embedder",
        lambda: MockEmbedder(dim=8),
    )
    e1 = get_embedder()
    reset_embedder()
    e2 = get_embedder()
    assert e1 is not e2
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_llm_embedding.py -v -m "not slow"`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/llm/embedding.py`**

```python
"""bge-m3 / sentence-transformers 包装 — 单例避免重复加载."""
from __future__ import annotations

import logging
import os
from typing import Protocol

logger = logging.getLogger(__name__)


class EmbedderProtocol(Protocol):
    def embed(self, text: str) -> list[float]: ...
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


class Embedder:
    """sentence-transformers 包装；首次加载约 1-3 秒.

    `BAAI/bge-m3` 默认 1024 维；中文 SOTA 之一，离线可用.
    """

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu") -> None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s on %s ...", model_name, device)
        self._model = SentenceTransformer(model_name, device=device)
        self.model_name = model_name

    def embed(self, text: str) -> list[float]:
        vec = self._model.encode(text, normalize_embeddings=True)
        return vec.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vecs = self._model.encode(texts, normalize_embeddings=True, batch_size=16)
        return [v.tolist() for v in vecs]


_instance: EmbedderProtocol | None = None


def _build_embedder() -> EmbedderProtocol:
    return Embedder(
        model_name=os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3"),
        device=os.environ.get("EMBEDDING_DEVICE", "cpu"),
    )


def get_embedder() -> EmbedderProtocol:
    """单例工厂 — 首次调用时加载模型."""
    global _instance
    if _instance is None:
        _instance = _build_embedder()
    return _instance


def reset_embedder() -> None:
    """测试用 — 清单例."""
    global _instance
    _instance = None
```

- [ ] **Step 4: 在 `pyproject.toml` 注册 slow marker**

`[tool.pytest.ini_options]` 节加 `markers`：

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v --cov=xs_abi --cov-report=term-missing"
asyncio_mode = "auto"
markers = [
    "slow: 真实加载大模型（bge-m3 首次 1.3GB），CI 默认跳过",
    "llm_real: 真实 LLM API 调用（要花钱），CI 默认跳过",
    "integration: 集成测试（vcr 重放），mock 默认开启",
]
```

并把默认 addopts 改成跳 slow + llm_real：

```toml
addopts = "-v --cov=xs_abi --cov-report=term-missing -m 'not slow and not llm_real'"
```

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_llm_embedding.py -v`
Expected: PASS（2/2，slow 默认跳过）。

> **Note:** 如要跑 `test_embedder_real_returns_correct_dim`：`pytest tests/test_llm_embedding.py -m slow -v`，首次会从 HuggingFace 下载 1.3GB 到 `~/.cache/huggingface/`。

- [ ] **Step 6: 提交**

```bash
git add xs_abi/llm/embedding.py tests/test_llm_embedding.py pyproject.toml
git commit -m "feat(llm): add bge-m3 embedder singleton with lazy load"
```

---

## Task 5: ChromaDB 向量库 + 语义层索引

**Files:**
- Create: `xs_abi/llm/vector_store.py`
- Create: `tests/test_llm_vector_store.py`

- [ ] **Step 1: 写失败的测试 `tests/test_llm_vector_store.py`**

```python
"""VectorStore — ChromaDB 包装 + 语义层批量索引."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.llm.mock import MockEmbedder
from xs_abi.llm.vector_store import MetricCandidate, VectorStore
from xs_abi.semantic.loader import load_directory


@pytest.fixture
def store(tmp_path: Path) -> VectorStore:
    return VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))


@pytest.fixture
def real_layer():
    return load_directory(Path("semantic/models"))


def test_index_semantic_layer_writes_metrics_and_dimensions(store, real_layer):
    store.index_semantic_layer(real_layer)
    assert store.count_metrics() >= 4
    assert store.count_dimensions() >= 1


def test_search_metric_returns_top_k(store, real_layer):
    store.index_semantic_layer(real_layer)
    results = store.search_metric("M3+ 不良率", top_k=3)
    assert len(results) <= 3
    assert all(isinstance(r, MetricCandidate) for r in results)
    assert all(0.0 <= r.distance <= 2.0 for r in results)  # cosine: 0=same, 2=opposite


def test_search_metric_returns_empty_when_no_index(store):
    results = store.search_metric("anything", top_k=3)
    assert results == []


def test_reindex_replaces_old_entries(store, real_layer):
    store.index_semantic_layer(real_layer)
    first_count = store.count_metrics()
    store.index_semantic_layer(real_layer)  # 二次索引不应翻倍
    assert store.count_metrics() == first_count


def test_search_dimension(store, real_layer):
    store.index_semantic_layer(real_layer)
    results = store.search_dimension("产品类型", top_k=2)
    assert len(results) >= 1
    assert any(r.name == "product_type" for r in results)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_llm_vector_store.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/llm/vector_store.py`**

```python
"""ChromaDB 向量库包装 — 语义层 metric/dimension 索引."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from xs_abi.llm.embedding import EmbedderProtocol, get_embedder
from xs_abi.semantic.loader import SemanticLayer


class MetricCandidate(BaseModel):
    name: str
    label: str
    synonyms: list[str] = []
    domain: str = ""
    distance: float = 0.0


class DimensionCandidate(BaseModel):
    name: str
    label: str
    synonyms: list[str] = []
    distance: float = 0.0


class VectorStore:
    """ChromaDB Persistent client + 双 collection（metrics / dimensions）."""

    def __init__(
        self,
        persist_dir: Path,
        embedder: EmbedderProtocol | None = None,
    ) -> None:
        import chromadb

        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._embedder = embedder or get_embedder()
        self._metric_coll = self._client.get_or_create_collection(
            "metrics", metadata={"hnsw:space": "cosine"},
        )
        self._dim_coll = self._client.get_or_create_collection(
            "dimensions", metadata={"hnsw:space": "cosine"},
        )

    def index_semantic_layer(self, layer: SemanticLayer) -> None:
        """重建 metric/dim 索引（每次启动跑，容忍 YAML 改动）."""
        # 全量重建避免脏数据
        self._reset_collection("metrics")
        self._reset_collection("dimensions")
        self._metric_coll = self._client.get_or_create_collection(
            "metrics", metadata={"hnsw:space": "cosine"},
        )
        self._dim_coll = self._client.get_or_create_collection(
            "dimensions", metadata={"hnsw:space": "cosine"},
        )

        metric_ids: list[str] = []
        metric_texts: list[str] = []
        metric_metas: list[dict] = []
        for d in layer.domains:
            for m in d.metrics:
                text = " ".join([m.label, m.name, *m.synonyms, m.description or ""])
                metric_ids.append(m.name)
                metric_texts.append(text)
                metric_metas.append({
                    "name": m.name,
                    "label": m.label,
                    "synonyms": "|".join(m.synonyms),
                    "domain": d.domain,
                })
        if metric_ids:
            embs = self._embedder.embed_batch(metric_texts)
            self._metric_coll.add(
                ids=metric_ids, embeddings=embs, documents=metric_texts, metadatas=metric_metas,
            )

        dim_ids: list[str] = []
        dim_texts: list[str] = []
        dim_metas: list[dict] = []
        for d in layer.domains:
            for dim in d.dimensions:
                text = " ".join([dim.label, dim.name, *dim.synonyms])
                dim_ids.append(dim.name)
                dim_texts.append(text)
                dim_metas.append({
                    "name": dim.name,
                    "label": dim.label,
                    "synonyms": "|".join(dim.synonyms),
                })
        if dim_ids:
            embs = self._embedder.embed_batch(dim_texts)
            self._dim_coll.add(
                ids=dim_ids, embeddings=embs, documents=dim_texts, metadatas=dim_metas,
            )

    def _reset_collection(self, name: str) -> None:
        try:
            self._client.delete_collection(name)
        except Exception:  # noqa: BLE001 — collection may not exist
            pass

    def count_metrics(self) -> int:
        return self._metric_coll.count()

    def count_dimensions(self) -> int:
        return self._dim_coll.count()

    def search_metric(self, query: str, top_k: int = 5) -> list[MetricCandidate]:
        if self._metric_coll.count() == 0:
            return []
        emb = self._embedder.embed(query)
        result = self._metric_coll.query(query_embeddings=[emb], n_results=top_k)
        return [
            MetricCandidate(
                name=m["name"],
                label=m["label"],
                synonyms=m["synonyms"].split("|") if m["synonyms"] else [],
                domain=m.get("domain", ""),
                distance=float(d),
            )
            for m, d in zip(result["metadatas"][0], result["distances"][0])
        ]

    def search_dimension(self, query: str, top_k: int = 5) -> list[DimensionCandidate]:
        if self._dim_coll.count() == 0:
            return []
        emb = self._embedder.embed(query)
        result = self._dim_coll.query(query_embeddings=[emb], n_results=top_k)
        return [
            DimensionCandidate(
                name=m["name"],
                label=m["label"],
                synonyms=m["synonyms"].split("|") if m["synonyms"] else [],
                distance=float(d),
            )
            for m, d in zip(result["metadatas"][0], result["distances"][0])
        ]
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_llm_vector_store.py -v`
Expected: PASS（5/5）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/llm/vector_store.py tests/test_llm_vector_store.py
git commit -m "feat(llm): add ChromaDB vector store with semantic layer indexing"
```

---

## Task 6: Agent State 与 Prompt 加载器

**Files:**
- Create: `xs_abi/agents/__init__.py`
- Create: `xs_abi/agents/state.py`
- Create: `xs_abi/agents/prompts.py`
- Create: `xs_abi/agents/prompts/_system_base.j2`
- Create: `tests/test_agents_state.py`
- Create: `tests/test_agents_prompts.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_state.py`**

```python
"""QueryState 与三个核心 schema."""
from __future__ import annotations

from xs_abi.agents.state import (
    AgentStep,
    LinkedMetric,
    ParsedIntent,
    QueryState,
)


def test_parsed_intent_defaults():
    intent = ParsedIntent(metrics=["overdue_rate_m3"])
    assert intent.dimensions == []
    assert intent.filters == {}
    assert intent.time_range is None
    assert intent.granularity is None


def test_linked_metric_required_fields():
    lm = LinkedMetric(
        name="overdue_rate_m3", confidence=0.9,
        matched_synonym="不良率", reason="语义相似",
    )
    assert lm.name == "overdue_rate_m3"
    assert lm.confidence == 0.9


def test_query_state_starts_empty():
    state = QueryState(user_query="今年三月不良率")
    assert state.parsed_intent is None
    assert state.linked_metrics == []
    assert state.sql_path is None
    assert state.generated_sql is None
    assert state.columns == []
    assert state.rows == []
    assert state.execution_error is None
    assert state.chart_type is None
    assert state.chart_option is None
    assert state.agent_trace == []
    assert state.refine_count == 0


def test_agent_step_serializes():
    step = AgentStep(name="Planner", duration_ms=120, status="success", summary="ok")
    d = step.model_dump()
    assert d["name"] == "Planner"
    assert d["detail"] == {}
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_state.py -v`
Expected: FAIL。

- [ ] **Step 3: 写 `xs_abi/agents/__init__.py`**

```python
"""Phase 3: 真 LLM agent + LangGraph 编排."""
```

- [ ] **Step 4: 写 `xs_abi/agents/state.py`**

```python
"""QueryState + 子 schema — LangGraph 节点之间共享的全局状态."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ParsedIntent(_Base):
    """Planner 输出 — 用户 query 的结构化意图."""
    metrics: list[str]
    dimensions: list[str] = Field(default_factory=list)
    filters: dict[str, str] = Field(default_factory=dict)
    time_range: dict[str, str] | None = None  # {"start": "2026-03-01", "end": "2026-03-31"}
    granularity: Literal["day", "month", "quarter"] | None = None


class LinkedMetric(_Base):
    """Entity Linker 输出 — 用户词到 certified metric 的映射."""
    name: str
    confidence: float
    matched_synonym: str
    reason: str


class AgentStep(_Base):
    """与 Phase 2 app/api.AgentStep 字段对齐 — 不在此处重写定义.

    Phase 2 用 dataclass，Phase 3 用 Pydantic（同字段同语义）；
    orchestrator 在最后转成 dataclass 给前端.
    """
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = Field(default_factory=dict)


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
    refine_count: int = 0  # Phase 4 用，B 阶段恒 0
```

- [ ] **Step 5: 跑测试确认通过**

Run: `pytest tests/test_agents_state.py -v`
Expected: PASS（4/4）。

- [ ] **Step 6: 写 prompts 加载器测试 `tests/test_agents_prompts.py`**

```python
"""Jinja2 prompt 加载器."""
from __future__ import annotations

import pytest

from xs_abi.agents.prompts import render_prompt


def test_render_planner_prompt():
    rendered = render_prompt("planner", user_query="今年三月不良率")
    assert "今年三月不良率" in rendered
    assert "JSON" in rendered.upper() or "json" in rendered


def test_render_unknown_prompt_raises():
    with pytest.raises(FileNotFoundError):
        render_prompt("nonexistent", x=1)


def test_render_with_dict_var():
    # entity_linker 用 candidates_json 这种结构化变量
    rendered = render_prompt(
        "entity_linker",
        user_term="M3+",
        candidates_json='[{"name":"overdue_rate_m3"}]',
    )
    assert "M3+" in rendered
    assert "overdue_rate_m3" in rendered
```

- [ ] **Step 7: 跑测试确认失败**

Run: `pytest tests/test_agents_prompts.py -v`
Expected: FAIL（`render_prompt` 不存在 + .j2 文件不存在）。

- [ ] **Step 8: 写 `xs_abi/agents/prompts.py`**

```python
"""Jinja2 prompt 模板加载器 — `prompts/<name>.j2` 加载并渲染."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

_TEMPLATE_DIR = Path(__file__).parent / "prompts"
_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    undefined=StrictUndefined,  # 缺变量直接报错，避免静默失败
    autoescape=False,            # prompt 不是 HTML
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_prompt(name: str, **vars: Any) -> str:
    """渲染 `prompts/<name>.j2`；缺变量抛 UndefinedError."""
    path = _TEMPLATE_DIR / f"{name}.j2"
    if not path.exists():
        raise FileNotFoundError(f"prompt template not found: {path}")
    return _env.get_template(f"{name}.j2").render(**vars)
```

- [ ] **Step 9: 写 `xs_abi/agents/prompts/_system_base.j2`**

```jinja
你是银行消金（消费金融）BI 系统的 AI 助手。
- 严格按业务规则回答，不编造未验证的数据
- 涉及指标定义时优先以治理层（certified=true）为准
- 排除核销贷款（loan_status='CHARGED_OFF'）默认行为
```

- [ ] **Step 10: 写 `xs_abi/agents/prompts/planner.j2`**

```jinja
你是银行消金 BI 系统的意图解析助手。把用户的中文问题解析成结构化 JSON。

可用 metric（仅供识别意图，不必完全匹配 — Entity Linker 会做最终映射）：
- M3+ 逾期率 (overdue_rate_m3) - 同义: M3+, 90+逾期率, 不良率
- 新增放款金额 (new_loan_amount) - 同义: 放款额, 新发放贷款
- 在贷余额 (principal_balance) - 同义: 余额, 本金余额
- 审批通过率 (approval_rate) - 同义: 通过率, 过件率
- 模型 KS (model_v2_ks) - 同义: 模型表现, ks
- 催收回收率 (collection_recovery_rate) - 同义: 催回率

可用维度: product_type / channel / region / stat_date / apply_date

输出 JSON（严格遵守 schema）:
{
  "metrics": ["<metric label or synonym>"],
  "dimensions": ["<dim>"] | [],
  "filters": {"<key>": "<value>"} | {},
  "time_range": {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"} | null,
  "granularity": "day" | "month" | "quarter" | null
}

时间表达推理示例:
- "今年三月" → start=2026-03-01, end=2026-03-31, granularity=month
- "Q1" → start=2026-01-01, end=2026-03-31, granularity=quarter
- "上个月" → 当前月减 1
- 没明确时间 → time_range=null

用户问题: {{ user_query }}
```

- [ ] **Step 11: 写 `xs_abi/agents/prompts/entity_linker.j2`**

```jinja
用户问的指标 "{{ user_term }}" 最匹配以下哪个 certified metric？

候选（按 embedding 相似度排序）:
{{ candidates_json }}

判断规则:
- 同义词命中（如"不良率"≈"逾期率"）→ confidence ≥ 0.85
- 语义相近（如"借了多少钱"≈"放款额"）→ 0.6-0.85
- 模糊匹配 → 0.4-0.6
- 无法匹配 → selected=null, confidence < 0.4

输出 JSON:
{"selected": "<metric_name> | null", "confidence": 0.0-1.0, "matched_synonym": "<原句中的词>", "reason": "<≤30 字>"}
```

- [ ] **Step 12: 写 `xs_abi/agents/prompts/sql_composer_c.j2`**

```jinja
你是银行消金 BI 的 SQL 生成器。基于以下 schema 和用户问题生成 DuckDB SQL。

可用表：
{{ schema_ddl }}

用户问题: {{ user_query }}
解析意图: {{ parsed_intent_json }}

约束（违反一律视为非法）：
1. 只允许 SELECT，禁止 DROP / INSERT / UPDATE / DELETE / ALTER / TRUNCATE
2. 用 DuckDB 方言（strftime / DATE_TRUNC 等）
3. 默认排除核销: loan_status IN ('NORMAL', 'OVERDUE')
4. 时间维度优先用 stat_date（贷款）或 apply_date（申请）
5. 表名限定在以下白名单：dws_loan_daily_snapshot / dwd_loan_apply / dws_model_monitor_daily / dwd_collection_case

few-shot 示例:
{{ few_shot_examples }}

输出 JSON: {"sql": "<DuckDB SELECT 语句>", "rationale": "<≤50 字解释>"}
```

- [ ] **Step 13: 写 `xs_abi/agents/prompts/viz_picker.j2`**

```jinja
基于以下查询结果选最合适的图表类型。

用户原问: {{ user_query }}
列名: {{ columns_json }}
前 5 行: {{ rows_preview_json }}

候选: kpi（单值卡片）/ line（折线，时间序列）/ bar（柱状，分类对比）/ table（表格兜底）

输出 JSON: {"chart_type": "kpi" | "line" | "bar" | "table", "reason": "<≤20 字>"}
```

- [ ] **Step 14: 跑 prompts 测试确认通过**

Run: `pytest tests/test_agents_prompts.py -v`
Expected: PASS（3/3）。

- [ ] **Step 15: 提交**

```bash
git add xs_abi/agents/__init__.py xs_abi/agents/state.py xs_abi/agents/prompts.py xs_abi/agents/prompts/ tests/test_agents_state.py tests/test_agents_prompts.py
git commit -m "feat(agents): add QueryState schemas and Jinja2 prompt templates"
```

---

## Task 7: Planner agent

**Files:**
- Create: `xs_abi/agents/planner.py`
- Create: `tests/test_agents_planner.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_planner.py`**

```python
"""Planner agent — query → ParsedIntent."""
from __future__ import annotations

import pytest

from xs_abi.agents.planner import plan
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockLLMClient


@pytest.mark.asyncio
async def test_plan_extracts_metric_and_time():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(
            metrics=["不良率"],
            dimensions=[],
            filters={"product_type": "CL"},
            time_range={"start": "2026-03-01", "end": "2026-03-31"},
            granularity="month",
        ),
    ])
    intent = await plan("今年三月份消费贷的不良率", llm=mock)
    assert intent.metrics == ["不良率"]
    assert intent.time_range["start"] == "2026-03-01"
    assert intent.granularity == "month"


@pytest.mark.asyncio
async def test_plan_passes_user_query_to_prompt():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["放款额"]),
    ])
    await plan("Q1 消费贷新增放款金额", llm=mock)
    assert len(mock.calls) == 1
    assert "Q1 消费贷新增放款金额" in mock.calls[0]["user"]


@pytest.mark.asyncio
async def test_plan_handles_dimension_split():
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["在贷余额"], dimensions=["product_type"]),
    ])
    intent = await plan("在贷余额按产品类型拆", llm=mock)
    assert intent.dimensions == ["product_type"]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_planner.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/agents/planner.py`**

```python
"""Planner agent — 用户中文问题 → ParsedIntent."""
from __future__ import annotations

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.base import LLMClient

_SYSTEM = (
    "你是银行消金 BI 的意图解析助手。严格按 JSON schema 输出，不要返回任何额外文本。"
)


async def plan(user_query: str, llm: LLMClient) -> ParsedIntent:
    """解析中文 query 成 ParsedIntent；JSON schema 校验失败由 LLMClient 自带 retry."""
    user_prompt = render_prompt("planner", user_query=user_query)
    result = await llm.complete_json(
        system=_SYSTEM,
        user=user_prompt,
        schema=ParsedIntent,
        temperature=0.0,  # 确定性
    )
    return result  # type: ignore[return-value]
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_planner.py -v`
Expected: PASS（3/3）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/planner.py tests/test_agents_planner.py
git commit -m "feat(agents): add Planner — query to ParsedIntent"
```

---

## Task 8: Entity Linker（embedding 召回 + LLM 重排）

**Files:**
- Create: `xs_abi/agents/entity_linker.py`
- Create: `tests/test_agents_entity_linker.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_entity_linker.py`**

```python
"""Entity Linker — embedding 召回 + LLM 重排."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from xs_abi.agents.entity_linker import link_entities
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _RerankResp(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture
def store(tmp_path: Path) -> VectorStore:
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    return s


@pytest.mark.asyncio
async def test_link_entities_high_confidence_returns_path_a(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="overdue_rate_m3", confidence=0.92,
                   matched_synonym="不良率", reason="语义同义"),
    ])
    intent = ParsedIntent(metrics=["不良率"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"
    assert len(linked) == 1
    assert linked[0].name == "overdue_rate_m3"
    assert linked[0].confidence == 0.92


@pytest.mark.asyncio
async def test_link_entities_low_confidence_returns_path_c(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected=None, confidence=0.3, matched_synonym="", reason="未知"),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "C"
    assert linked == []


@pytest.mark.asyncio
async def test_link_entities_threshold_boundary_at_0_7(store):
    """confidence == 0.7 走 A；< 0.7 走 C."""
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="approval_rate", confidence=0.7,
                   matched_synonym="过件率", reason="近义"),
    ])
    intent = ParsedIntent(metrics=["过件率"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"


@pytest.mark.asyncio
async def test_link_entities_multiple_metrics(store):
    mock = MockLLMClient(json_responses=[
        _RerankResp(selected="overdue_rate_m3", confidence=0.9,
                   matched_synonym="不良率", reason=""),
        _RerankResp(selected="new_loan_amount", confidence=0.85,
                   matched_synonym="放款额", reason=""),
    ])
    intent = ParsedIntent(metrics=["不良率", "放款额"])
    linked, path = await link_entities(intent, store, mock)
    assert path == "A"
    assert len(linked) == 2
    assert {l.name for l in linked} == {"overdue_rate_m3", "new_loan_amount"}


@pytest.mark.asyncio
async def test_link_entities_empty_intent_returns_path_c(store, mock_llm):
    intent = ParsedIntent(metrics=[])
    linked, path = await link_entities(intent, store, mock_llm)
    assert path == "C"
    assert linked == []
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_entity_linker.py -v`
Expected: FAIL。

- [ ] **Step 3: 写 `xs_abi/agents/entity_linker.py`**

```python
"""Entity Linker — embedding top-K 召回 + LLM 重排 + 0.7 阈值分流."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.base import LLMClient
from xs_abi.llm.vector_store import VectorStore

CONFIDENCE_THRESHOLD = 0.7


class _RerankResponse(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


async def link_entities(
    intent: ParsedIntent,
    vector_store: VectorStore,
    llm: LLMClient,
) -> tuple[list[LinkedMetric], Literal["A", "C"]]:
    """对 intent.metrics 每个 user term 做 embedding 召回 + LLM 重排.

    返回 (linked_metrics, path)：
    - 任一 term confidence < 0.7 → path = "C"
    - 全部 ≥ 0.7 → path = "A"
    - intent.metrics 为空 → ([], "C")
    """
    if not intent.metrics:
        return [], "C"

    linked: list[LinkedMetric] = []
    for term in intent.metrics:
        candidates = vector_store.search_metric(term, top_k=5)
        if not candidates:
            return [], "C"
        candidates_json = json.dumps(
            [{"name": c.name, "label": c.label, "synonyms": c.synonyms} for c in candidates],
            ensure_ascii=False,
        )
        rerank = await llm.complete_json(
            system="你帮用户把口语词映射到 certified metric。严格 JSON。",
            user=render_prompt("entity_linker", user_term=term, candidates_json=candidates_json),
            schema=_RerankResponse,
            temperature=0.0,
        )
        if rerank.selected is None or rerank.confidence < CONFIDENCE_THRESHOLD:
            return [], "C"
        linked.append(LinkedMetric(
            name=rerank.selected,
            confidence=rerank.confidence,
            matched_synonym=rerank.matched_synonym or term,
            reason=rerank.reason or "",
        ))
    return linked, "A"
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_entity_linker.py -v`
Expected: PASS（5/5）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/entity_linker.py tests/test_agents_entity_linker.py
git commit -m "feat(agents): add Entity Linker with embedding recall + LLM rerank"
```

---

## Task 9: SQL Composer A 路径（YAML 模板，无 LLM）

**Files:**
- Create: `xs_abi/agents/sql_composer.py`（含 A 路径）
- Create: `tests/test_agents_sql_composer.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_sql_composer.py`（A 路径部分）**

```python
"""SQL Composer A 路径 = 模板组装；C 路径 = LLM 自由生成."""
from __future__ import annotations

from pydantic import BaseModel

import pytest

from xs_abi.agents.sql_composer import compose_a, compose_c
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.mock import MockLLMClient


# ===== Path A =====

def test_compose_a_overdue_rate_with_filters():
    intent = ParsedIntent(
        metrics=["不良率"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, rationale = compose_a(intent, linked)
    assert "overdue_days >= 90" in sql
    assert "stat_date = DATE '2026-03-31'" in sql
    assert "product_type = 'CL'" in sql
    assert "A 路径" in rationale


def test_compose_a_new_loan_amount_uses_month():
    intent = ParsedIntent(
        metrics=["放款额"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
        granularity="month",
    )
    linked = [LinkedMetric(name="new_loan_amount", confidence=0.9,
                          matched_synonym="放款额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "'2026-03'" in sql
    assert "SUM(loan_amount)" in sql


def test_compose_a_principal_balance_no_filters():
    intent = ParsedIntent(
        metrics=["余额"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="principal_balance", confidence=0.9,
                          matched_synonym="余额", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "SUM(principal_balance)" in sql
    assert "stat_date = DATE '2026-03-31'" in sql


def test_compose_a_approval_rate_uses_month():
    intent = ParsedIntent(
        metrics=["通过率"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
        granularity="month",
    )
    linked = [LinkedMetric(name="approval_rate", confidence=0.9,
                          matched_synonym="通过率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "apply_status='APPROVED'" in sql
    assert "'2026-03'" in sql


def test_compose_a_with_dimension_groups_by_time():
    """带 dimensions 走时间序列变体（GROUP BY month）."""
    intent = ParsedIntent(
        metrics=["不良率"],
        dimensions=["stat_date"],
        granularity="month",
        filters={"product_type": "CL"},
        time_range={"start": "2025-04-01", "end": "2026-03-31"},
    )
    linked = [LinkedMetric(name="overdue_rate_m3", confidence=0.9,
                          matched_synonym="不良率", reason="")]
    sql, _ = compose_a(intent, linked)
    assert "GROUP BY" in sql.upper()
    assert "BETWEEN DATE '2025-04-01' AND DATE '2026-03-31'" in sql


def test_compose_a_unknown_metric_falls_back_to_c():
    intent = ParsedIntent(metrics=["未知"])
    linked = [LinkedMetric(name="not_in_metric_sql", confidence=0.9,
                          matched_synonym="未知", reason="")]
    with pytest.raises(KeyError):
        compose_a(intent, linked)
```

- [ ] **Step 2: 跑测试确认失败（A 路径全部）**

Run: `pytest tests/test_agents_sql_composer.py -v -k "compose_a"`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/agents/sql_composer.py` 的 A 路径部分**

```python
"""SQL Composer — A 模板路径（无 LLM）+ C 自由生成路径（LLM）."""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.data.metric_sql import METRIC_SQL
from xs_abi.llm.base import LLMClient


def compose_a(intent: ParsedIntent, linked: list[LinkedMetric]) -> tuple[str, str]:
    """A 路径 — 用 metric_sql.METRIC_SQL 模板 + intent 渲染 SQL.

    返回 (sql, rationale)。失败抛 KeyError（metric 不在治理库）.
    """
    if not linked:
        raise ValueError("compose_a requires at least one LinkedMetric")
    metric_name = linked[0].name

    # 时间序列变体：dimensions 含时间维度且 granularity=month → GROUP BY month
    if metric_name == "overdue_rate_m3" and intent.dimensions and intent.granularity == "month":
        return _compose_overdue_rate_trend(intent), "A 路径 · M3+ 月度趋势模板"

    # 标量变体 — 直接复用 metric_sql.py 的 lambda
    filters = _build_filters(intent, metric_name)
    sql_template = METRIC_SQL[metric_name]  # 不存在抛 KeyError
    sql = sql_template(filters).strip()
    return sql, f"A 路径 · 模板 {metric_name}"


def _build_filters(intent: ParsedIntent, metric_name: str) -> dict[str, str]:
    """根据 metric 需要的占位符把 intent 翻译成 metric_sql.lambda 的 filters dict."""
    f: dict[str, str] = dict(intent.filters)  # 透传业务 filter（product_type 等）
    tr = intent.time_range
    if metric_name in ("overdue_rate_m3", "principal_balance", "model_v2_ks"):
        # scalar at single date
        f.setdefault("stat_date", (tr or {}).get("end") or _today())
    elif metric_name in ("new_loan_amount", "approval_rate"):
        # 月份字符串 'YYYY-MM'
        if tr and tr.get("start"):
            f["month"] = tr["start"][:7]
        else:
            f.setdefault("month", _today()[:7])
    elif metric_name == "collection_recovery_rate":
        f.setdefault("enter_stage", intent.filters.get("enter_stage", "M3"))
    return f


def _today() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d")


def _compose_overdue_rate_trend(intent: ParsedIntent) -> str:
    """M3+ 按月趋势（time series 变体）— 用于 dimension=stat_date 场景."""
    f = intent.filters
    tr = intent.time_range or {"start": "2025-04-01", "end": "2026-03-31"}
    where_product = (
        f"AND product_type = '{f['product_type']}'" if "product_type" in f else ""
    )
    return (
        "SELECT\n"
        "    strftime(stat_date, '%Y-%m') AS month,\n"
        "    SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)\n"
        "    / NULLIF(SUM(principal_balance), 0) AS overdue_rate_m3\n"
        "FROM dws_loan_daily_snapshot\n"
        "WHERE loan_status IN ('NORMAL', 'OVERDUE')\n"
        f"  {where_product}\n"
        f"  AND stat_date BETWEEN DATE '{tr['start']}' AND DATE '{tr['end']}'\n"
        "GROUP BY 1\n"
        "ORDER BY 1"
    )


# ===== C 路径下面 Task 10 实现 =====

class _ComposerCResponse(BaseModel):
    sql: str
    rationale: str


async def compose_c(
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """C 路径 stub — Task 10 实现."""
    raise NotImplementedError
```

- [ ] **Step 4: 跑 A 路径测试确认通过**

Run: `pytest tests/test_agents_sql_composer.py -v -k "compose_a"`
Expected: PASS（6/6，含 KeyError 那一个）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/sql_composer.py tests/test_agents_sql_composer.py
git commit -m "feat(agents): add SQL Composer A path (template-based, no LLM)"
```

---

## Task 10: SQL Composer C 路径（LLM + few-shot）

**Files:**
- Modify: `xs_abi/agents/sql_composer.py`（实现 `compose_c`）
- Modify: `tests/test_agents_sql_composer.py`（追加 C 路径测试）

- [ ] **Step 1: 在 `tests/test_agents_sql_composer.py` 末尾追加 C 路径测试**

```python
# ===== Path C =====

@pytest.mark.asyncio
async def test_compose_c_calls_llm_with_schema_and_query():
    mock = MockLLMClient(json_responses=[
        _ComposerCMockResp(
            sql="SELECT COUNT(*) AS n FROM dws_loan_daily_snapshot WHERE loan_status='NORMAL'",
            rationale="未治理 — LLM 自由生成",
        ),
    ])
    intent = ParsedIntent(metrics=["客户数"])
    sql, rationale = await compose_c(intent, "30 岁以下客户多少", llm=mock)
    assert "SELECT" in sql
    assert "未治理" in rationale or "LLM" in rationale
    # prompt 含 schema 和原 query
    assert "30 岁以下客户多少" in mock.calls[0]["user"]
    assert "dws_loan_daily_snapshot" in mock.calls[0]["user"]


@pytest.mark.asyncio
async def test_compose_c_uses_few_shot_examples():
    mock = MockLLMClient(json_responses=[
        _ComposerCMockResp(sql="SELECT 1", rationale="ok"),
    ])
    await compose_c(ParsedIntent(metrics=["客户数"]), "客户多少", llm=mock)
    user_prompt = mock.calls[0]["user"]
    # few_shot_examples 至少含 1 个示例 SQL（如 SUM(loan_amount)）
    assert "SUM" in user_prompt or "COUNT" in user_prompt


class _ComposerCMockResp(BaseModel):
    sql: str
    rationale: str
```

并在文件顶部追加 import：

```python
from xs_abi.agents.sql_composer import compose_a, compose_c, _SCHEMA_DDL  # noqa
```

- [ ] **Step 2: 跑测试确认失败（C 路径还没实现）**

Run: `pytest tests/test_agents_sql_composer.py -v -k "compose_c"`
Expected: FAIL（NotImplementedError）。

- [ ] **Step 3: 修改 `xs_abi/agents/sql_composer.py` — 实现 C 路径 + 添加 schema DDL 与 few-shot**

替换文件内 `async def compose_c` stub 与下方 `_ComposerCResponse` 周边代码块：

```python
# ===== Path C =====

class _ComposerCResponse(BaseModel):
    sql: str
    rationale: str


_SCHEMA_DDL = """
-- 贷款日快照（最常用）
CREATE TABLE dws_loan_daily_snapshot (
    loan_id STRING, cust_id STRING, product_type STRING,
    channel STRING, region STRING,
    loan_amount DECIMAL(18,2), principal_balance DECIMAL(18,2),
    overdue_days INT, loan_status STRING,
    stat_date DATE, disbursement_date DATE,
    apr DECIMAL(6,4), term_months INT
);

-- 申请流水
CREATE TABLE dwd_loan_apply (
    apply_id STRING, cust_id STRING, apply_date DATE,
    apply_amount DECIMAL(18,2), product_type STRING,
    channel STRING, apply_status STRING  -- 'APPROVED'/'REJECTED'/'PENDING'
);

-- 模型监控（KS、AUC 等）
CREATE TABLE dws_model_monitor_daily (
    model_name STRING, stat_date DATE, ks DOUBLE, auc DOUBLE
);

-- 催收单
CREATE TABLE dwd_collection_case (
    case_id STRING, loan_id STRING, enter_stage STRING,
    exit_reason STRING, enter_date DATE, exit_date DATE
);
""".strip()


_FEW_SHOT = """
示例 1：
Q: 上个月信用卡放款金额
SQL: SELECT SUM(loan_amount) FROM dws_loan_daily_snapshot
     WHERE stat_date = disbursement_date
       AND product_type = 'CC'
       AND strftime(stat_date, '%Y-%m') = '2026-03';
Rationale: 信用卡 product_type=CC，放款日 = 快照日。

示例 2：
Q: 渠道 X 的审批通过率
SQL: SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0
     / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
     FROM dwd_loan_apply WHERE channel = 'X';
Rationale: 排除 PENDING；通过率 = APPROVED / 已结申请。
""".strip()


async def compose_c(
    intent: ParsedIntent,
    user_query: str,
    llm: LLMClient,
) -> tuple[str, str]:
    """C 路径 — 调 LLM 自由生成 SQL。返回 (sql, rationale)."""
    user_prompt = render_prompt(
        "sql_composer_c",
        schema_ddl=_SCHEMA_DDL,
        user_query=user_query,
        parsed_intent_json=intent.model_dump_json(),
        few_shot_examples=_FEW_SHOT,
    )
    response = await llm.complete_json(
        system="你是 DuckDB SQL 生成器。严格按 JSON schema 输出。",
        user=user_prompt,
        schema=_ComposerCResponse,
        temperature=0.0,
    )
    return response.sql.strip(), f"C 路径 · LLM 生成 — {response.rationale}"
```

注意：删除 Task 9 写的 `compose_c` stub 与 `_ComposerCResponse` 旧定义（避免重复）。

- [ ] **Step 4: 跑全部 SQL Composer 测试确认通过**

Run: `pytest tests/test_agents_sql_composer.py -v`
Expected: PASS（8/8）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/sql_composer.py tests/test_agents_sql_composer.py
git commit -m "feat(agents): add SQL Composer C path (LLM + schema DDL + few-shot)"
```

---

## Task 11: Viz Picker（规则优先 + LLM 兜底）

**Files:**
- Create: `xs_abi/agents/viz_picker.py`
- Create: `tests/test_agents_viz_picker.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_viz_picker.py`**

```python
"""Viz Picker — 规则优先；规则匹配不到才调 LLM."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from xs_abi.agents.viz_picker import pick_viz
from xs_abi.llm.mock import MockLLMClient


def test_rule_kpi_for_single_value():
    chart_type, option = pick_viz(["balance"], [[1234567]], "在贷余额")
    assert chart_type == "kpi"
    assert option["value"] == 1234567


def test_rule_line_for_time_series():
    rows = [["2026-01", 0.04], ["2026-02", 0.05], ["2026-03", 0.05]]
    chart_type, option = pick_viz(["month", "rate"], rows, "M3+ 趋势")
    assert chart_type == "line"
    assert option["xAxis"]["data"] == ["2026-01", "2026-02", "2026-03"]


def test_rule_bar_for_categorical():
    rows = [["CC", 100], ["CL", 200], ["AUTO", 50]]
    chart_type, option = pick_viz(["product", "amount"], rows, "产品分布")
    assert chart_type == "bar"


def test_rule_table_for_too_many_rows():
    rows = [[f"r{i}", i] for i in range(20)]
    chart_type, _ = pick_viz(["k", "v"], rows, "明细")
    assert chart_type == "table"


def test_rule_table_for_multi_columns():
    rows = [["a", 1, "x"]]
    chart_type, _ = pick_viz(["c1", "c2", "c3"], rows, "?")
    assert chart_type == "table"


@pytest.mark.asyncio
async def test_llm_fallback_when_no_rule_matches():
    """0 行 0 列 → 规则不命中 → 走 LLM."""
    class _Resp(BaseModel):
        chart_type: str
        reason: str
    mock = MockLLMClient(json_responses=[_Resp(chart_type="table", reason="no data")])
    chart_type, _ = await pick_viz([], [], "?", llm=mock)
    assert chart_type == "table"
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_viz_picker.py -v`
Expected: FAIL。

- [ ] **Step 3: 写 `xs_abi/agents/viz_picker.py`**

```python
"""Viz Picker — 规则优先，LLM 兜底.

注意: pick_viz 同时支持同步与异步调用：
- 不传 llm 时同步返回（规则匹配命中场景，覆盖 90%）
- 传 llm 时异步（仅当规则不命中才会真调 LLM）
"""
from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.llm.base import LLMClient


_TIME_HINTS = ("date", "month", "year", "quarter", "时间", "日期", "月")


class _VizResponse(BaseModel):
    chart_type: str
    reason: str = ""


def pick_viz(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient | None = None,
) -> Any:
    """返回 (chart_type, echarts_option)；llm 传入时未命中规则会异步调用."""
    rule_result = _try_rules(columns, rows)
    if rule_result is not None:
        return rule_result

    if llm is None:
        return "table", _table_option(columns, rows)

    # async fallback
    return _llm_fallback(columns, rows, user_query, llm)


def _try_rules(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    n_rows = len(rows)
    n_cols = len(columns)
    if n_rows == 0 or n_cols == 0:
        return None
    if n_rows == 1 and n_cols == 1:
        return "kpi", {"value": rows[0][0], "label": columns[0]}
    if n_cols == 2 and n_rows <= 50:
        c0_lower = columns[0].lower()
        if any(h in c0_lower for h in _TIME_HINTS):
            return "line", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "line"}],
            }
        if n_rows <= 10:
            return "bar", {
                "xAxis": {"type": "category", "data": [r[0] for r in rows]},
                "yAxis": {"type": "value"},
                "series": [{"data": [r[1] for r in rows], "type": "bar"}],
            }
    return "table", _table_option(columns, rows)


def _table_option(columns: list[str], rows: list[list]) -> dict:
    return {"columns": columns, "rows": rows}


async def _llm_fallback(
    columns: list[str],
    rows: list[list],
    user_query: str,
    llm: LLMClient,
) -> tuple[str, dict]:
    user_prompt = render_prompt(
        "viz_picker",
        user_query=user_query,
        columns_json=json.dumps(columns, ensure_ascii=False),
        rows_preview_json=json.dumps(rows[:5], ensure_ascii=False, default=str),
    )
    resp = await llm.complete_json(
        system="你是数据可视化助手。严格 JSON。",
        user=user_prompt,
        schema=_VizResponse,
        temperature=0.0,
    )
    chart_type = resp.chart_type if resp.chart_type in ("kpi", "line", "bar", "table") else "table"
    return chart_type, _table_option(columns, rows)
```

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_viz_picker.py -v`
Expected: PASS（6/6）。

> **Note：** 规则覆盖率 90% 验证由 Task 14 vcr 集成测试 + Task 15 UAT 完成。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/viz_picker.py tests/test_agents_viz_picker.py
git commit -m "feat(agents): add Viz Picker (rule-first, LLM fallback)"
```

---

## Task 12: LangGraph Orchestrator + 流式事件

**Files:**
- Create: `xs_abi/agents/orchestrator.py`
- Create: `tests/test_agents_orchestrator.py`

- [ ] **Step 1: 写失败的测试 `tests/test_agents_orchestrator.py`**

```python
"""Orchestrator — LangGraph 状态机 + 流式 events."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from xs_abi.agents.orchestrator import build_graph, run_graph
from xs_abi.agents.state import LinkedMetric, ParsedIntent, QueryState
from xs_abi.app.api import StateUpdate
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture
def store(tmp_path: Path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    return s


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    """完整跑一次 build 拿到能 query 的 DB（与 test_app_api 同款）."""
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.mark.asyncio
async def test_run_graph_path_a_emits_seven_steps(store, built_db):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.92, matched_synonym="余额", reason=""),
    ])
    updates: list[StateUpdate] = []
    async for u in run_graph("在贷余额", db_path=built_db, llm=mock, vector_store=store):
        updates.append(u)
    started = [u for u in updates if u.kind == "agent_started"]
    completed = [u for u in updates if u.kind == "agent_completed"]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "A"
    assert len(started) == len(completed) >= 5  # 7 步 Phase 2 兼容


@pytest.mark.asyncio
async def test_run_graph_path_c_when_low_confidence(store, built_db):
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["客户老王"]),
        _Rerank(selected=None, confidence=0.2, reason="PII 无法映射"),
        _CResp(sql="SELECT COUNT(*) FROM dws_loan_daily_snapshot", rationale="未治理"),
    ])
    updates = []
    async for u in run_graph("客户老王的贷款情况", db_path=built_db, llm=mock, vector_store=store):
        updates.append(u)
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "C"
    assert finals[0].payload.certified is False


@pytest.mark.asyncio
async def test_run_graph_emits_error_on_executor_failure(store, built_db):
    class _CResp(BaseModel):
        sql: str
        rationale: str
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["未知"]),
        _Rerank(selected=None, confidence=0.1, reason="?"),
        _CResp(sql="SELECT * FROM nonexistent_table", rationale="bad"),
    ])
    updates = []
    async for u in run_graph("?", db_path=built_db, llm=mock, vector_store=store):
        updates.append(u)
    error_updates = [u for u in updates if u.kind == "error"]
    assert len(error_updates) >= 1


def test_build_graph_returns_compiled_graph(store):
    mock = MockLLMClient()
    graph = build_graph(llm=mock, vector_store=store, db_path=Path("/tmp/x"))
    # LangGraph compiled graph 至少有 invoke / astream 方法
    assert hasattr(graph, "ainvoke") or hasattr(graph, "astream")
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_agents_orchestrator.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写 `xs_abi/agents/orchestrator.py`**

```python
"""LangGraph 编排 — 拼装 4 个 agent 节点 + Executor + 流式 events.

拓扑（Phase 3 简化版）：
  START → Planner → EntityLinker → (A: Composer A | C: Composer C) → Executor → VizPicker → END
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
from xs_abi.agents.sql_composer import compose_a, compose_c
from xs_abi.agents.state import AgentStep, QueryState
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
        t0 = time.time()
        try:
            if state.sql_path == "A":
                sql, rationale = compose_a(state.parsed_intent, state.linked_metrics)
            else:
                sql, rationale = await compose_c(state.parsed_intent, state.user_query, llm)
            state.generated_sql = sql
            state.composer_rationale = rationale
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration, status="success",
                summary=rationale,
                detail={"sql": sql, "path": state.sql_path},
            ))
        except Exception as e:  # noqa: BLE001
            state.execution_error = f"Composer failed: {e}"
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=int((time.time() - t0) * 1000),
                status="failed", summary=str(e),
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
        return state
    return node


# ============== 路由 ==============

def _route_after_linker(state: QueryState) -> Literal["composer", "end_error"]:
    return "end_error" if state.execution_error else "composer"


def _route_after_executor(state: QueryState) -> Literal["viz", "end_error"]:
    return "end_error" if state.execution_error else "viz"


# ============== Graph 构造 ==============

def build_graph(llm: LLMClient, vector_store: VectorStore, db_path: Path):
    """构造编译后的 LangGraph state machine."""
    g = StateGraph(QueryState)
    g.add_node("planner", _make_planner_node(llm))
    g.add_node("entity_linker", _make_entity_linker_node(llm, vector_store))
    g.add_node("composer", _make_composer_node(llm))
    g.add_node("executor", _make_executor_node(db_path))
    g.add_node("viz_picker", _make_viz_picker_node(llm))

    g.add_edge(START, "planner")
    g.add_edge("planner", "entity_linker")
    g.add_conditional_edges(
        "entity_linker", _route_after_linker,
        {"composer": "composer", "end_error": END},
    )
    g.add_edge("composer", "executor")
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
    """跑 graph 并把 LangGraph 节点事件转成前端契约的 StateUpdate."""
    if llm is None:
        from xs_abi.llm.base import get_llm_client
        llm = get_llm_client()
    if vector_store is None:
        from xs_abi.llm.vector_store import VectorStore as _VS
        vector_store = _VS(persist_dir=Path("data/chroma"))

    graph = build_graph(llm=llm, vector_store=vector_store, db_path=db_path)
    initial = QueryState(user_query=query)

    # 节点名 → 前端 agent 名
    name_map = {
        "planner": "Planner",
        "entity_linker": "Entity Linker",
        "composer": "SQL Composer",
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

- [ ] **Step 4: 跑测试确认通过**

Run: `pytest tests/test_agents_orchestrator.py -v`
Expected: PASS（4/4）。

- [ ] **Step 5: 提交**

```bash
git add xs_abi/agents/orchestrator.py tests/test_agents_orchestrator.py
git commit -m "feat(agents): add LangGraph orchestrator with streaming events"
```

---

## Task 13: 切换 app/api.py 到 orchestrator（保留契约）

**Files:**
- Modify: `xs_abi/app/api.py`
- Create: `tests/test_app_api_phase3.py`

- [ ] **Step 1: 写 migration 测试 `tests/test_app_api_phase3.py`**

```python
"""验证 app/api.run_query 切到 orchestrator 后契约不变."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from xs_abi.app.api import StateUpdate, run_query
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "x.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.fixture
def store(tmp_path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    return s


@pytest.mark.asyncio
async def test_run_query_returns_state_updates_phase3(built_db, store):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.91, matched_synonym="余额", reason=""),
    ])
    with patch("xs_abi.app.api._get_llm_client", return_value=mock), \
         patch("xs_abi.app.api._get_vector_store", return_value=store):
        updates = [u async for u in run_query("在贷余额", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "A"
    # 仍然是 dataclass 契约（前端 isinstance 检查）
    assert hasattr(finals[0].payload, "metric")
    assert hasattr(finals[0].payload, "rows")
```

- [ ] **Step 2: 跑测试确认失败（patch target 不存在）**

Run: `pytest tests/test_app_api_phase3.py -v`
Expected: FAIL。

- [ ] **Step 3: 改写 `xs_abi/app/api.py`**

整个文件覆盖为：

```python
"""Phase 3 query API — 委托给 LangGraph orchestrator.

StateUpdate / QueryResult / AgentStep 数据契约保持 Phase 2 形态（前端零改动）.
内部实现从 Phase 2 mock 切到真 LLM 编排.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Literal, Optional

from xs_abi.semantic.loader import load_directory


# ============== Data contracts (Phase 2 兼容，前端 import 这些) ==============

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
    chart_type: str
    duration_ms: int


@dataclass
class StateUpdate:
    kind: Literal["agent_started", "agent_completed", "final_result", "error"]
    agent: Optional[str] = None
    payload: object = None


# ============== 客户端工厂（测试可 patch 此处） ==============

def _get_llm_client():
    from xs_abi.llm.base import get_llm_client
    return get_llm_client()


def _get_vector_store():
    from xs_abi.llm.vector_store import VectorStore
    store = VectorStore(persist_dir=Path("data/chroma"))
    if store.count_metrics() == 0:
        store.index_semantic_layer(load_directory(Path("semantic/models")))
    return store


# ============== 公共 API ==============

async def run_query(
    query: str,
    db_path: Optional[Path] = None,
) -> AsyncIterator[StateUpdate]:
    """运行用户查询；流式 yield agent 进度 + 最终结果."""
    if db_path is None:
        db_path = Path("duckdb/xs_abi.duckdb")
    from xs_abi.agents.orchestrator import run_graph

    llm = _get_llm_client()
    store = _get_vector_store()
    async for update in run_graph(query, db_path=db_path, llm=llm, vector_store=store):
        yield update


def get_metric_tree() -> list[dict]:
    """从语义层加载指标树供左侧栏展示（Phase 2 接口未变）."""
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

- [ ] **Step 4: 跑迁移测试确认通过**

Run: `pytest tests/test_app_api_phase3.py -v`
Expected: PASS（1/1）。

- [ ] **Step 5: 修复/删除 Phase 2 旧 API 测试**

Phase 2 的 `tests/test_app_api.py` 大量断言 mock 模式（`_PATTERNS`），现在不再相关。把它整个改写成兼容 Phase 3 的版本，整个文件覆盖：

```python
"""Phase 3 app/api 兼容性测试 — 检查公共契约 + 数据流通."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from xs_abi.agents.state import ParsedIntent
from xs_abi.app.api import (
    AgentStep,
    QueryResult,
    StateUpdate,
    get_metric_tree,
    run_query,
)
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "x.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.fixture
def store(tmp_path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    return s


def test_agent_step_dataclass_fields():
    step = AgentStep(name="x", duration_ms=1, status="success", summary="s")
    assert step.detail == {}


def test_get_metric_tree_returns_domains():
    tree = get_metric_tree()
    assert len(tree) >= 1
    assert all("metrics" in d for d in tree)


@pytest.mark.asyncio
async def test_run_query_path_a_balance(built_db, store):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.91, matched_synonym="余额"),
    ])
    with patch("xs_abi.app.api._get_llm_client", return_value=mock), \
         patch("xs_abi.app.api._get_vector_store", return_value=store):
        updates = [u async for u in run_query("在贷余额", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    qr: QueryResult = finals[0].payload
    assert qr.path == "A"
    assert qr.certified is True
    assert qr.metric == "principal_balance"


@pytest.mark.asyncio
async def test_run_query_emits_state_updates_in_order(built_db, store):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.91, matched_synonym="余额"),
    ])
    with patch("xs_abi.app.api._get_llm_client", return_value=mock), \
         patch("xs_abi.app.api._get_vector_store", return_value=store):
        updates: list[StateUpdate] = [u async for u in run_query("在贷余额", db_path=built_db)]
    starts = [u for u in updates if u.kind == "agent_started"]
    completes = [u for u in updates if u.kind == "agent_completed"]
    assert len(starts) == len(completes)
    assert len(starts) >= 5  # planner + linker + composer + executor + viz
```

- [ ] **Step 6: 跑全套 app 测试确认通过**

Run: `pytest tests/test_app_api.py tests/test_app_api_phase3.py -v`
Expected: PASS（4 + 1）。

- [ ] **Step 7: 修复 e2e 测试 — 注入 mock LLM**

Phase 2 的 `tests/test_app_e2e.py` 走完整 NiceGUI 流程会真实触发 `run_query`。Phase 3 后这会尝试调真实 LLM，CI 没 key 一定失败。给它加 mock 注入：

整个文件覆盖 `tests/test_app_e2e.py`：

```python
"""E2E smoke test using NiceGUI's User testing harness.

确认核心闭环：打开 → 看到空态 → 点推荐 chip → 看到结果（mock LLM）.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import patch

import pytest
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation
from pydantic import BaseModel

from xs_abi.agents.state import ParsedIntent
from xs_abi.app.main import _build_page  # noqa: F401  registers @ui.page("/") on import
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture(scope="session", autouse=True)
def _ensure_db():
    """E2E 测试需要真实 DuckDB 文件存在."""
    from xs_abi.data.build import build
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        build(Path("semantic/config/seed.yml"), db_path, seed=42)


@pytest.fixture
def _patched_llm_and_store(tmp_path):
    """注入 MockLLMClient（M3+ 趋势 chip → A 路径）+ MockEmbedder VectorStore."""
    store = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    store.index_semantic_layer(load_directory(Path("semantic/models")))

    def _mk_mock():
        return MockLLMClient(json_responses=[
            ParsedIntent(
                metrics=["不良率"],
                dimensions=["stat_date"],
                filters={"product_type": "CL"},
                granularity="month",
                time_range={"start": "2025-04-01", "end": "2026-03-31"},
            ),
            _Rerank(selected="overdue_rate_m3", confidence=0.92,
                   matched_synonym="不良率", reason="同义"),
        ])

    with patch("xs_abi.app.api._get_llm_client", side_effect=_mk_mock), \
         patch("xs_abi.app.api._get_vector_store", return_value=store):
        yield


@pytest.fixture
async def user(_patched_llm_and_store) -> AsyncGenerator[User, None]:
    """Override NiceGUI's default user fixture with our app's root page."""
    async with user_simulation(root=_build_page) as u:
        yield u


async def test_initial_page_shows_empty_state(user: User):
    """打开页面应看到空态提示."""
    await user.open("/")
    await user.should_see("问点什么？")


async def test_clicking_recommended_chip_runs_query(user: User):
    """点推荐 chip → 应看到结果."""
    await user.open("/")
    await user.should_see("📊 消费贷 M3+ 趋势")
    user.find("📊 消费贷 M3+ 趋势").click()
    # 等待结果（最多重试 30 次）
    await user.should_see("命中治理指标", retries=30)
```

- [ ] **Step 8: 跑全套 pytest 确认未破坏 Phase 1/2**

Run: `pytest -x`
Expected: 全绿（≥ 130 个）。

- [ ] **Step 9: 提交**

```bash
git add xs_abi/app/api.py tests/test_app_api.py tests/test_app_api_phase3.py tests/test_app_e2e.py
git commit -m "refactor(app): migrate run_query from mock to LangGraph orchestrator"
```

---

## Task 14: vcr cassette 集成测试（5 个真实问句）

**Files:**
- Create: `tests/test_integration_vcr.py`
- Create: `tests/cassettes/.gitkeep`

- [ ] **Step 1: 加 vcr fixture 到 `tests/conftest.py`**

在文件末尾追加：

```python
@pytest.fixture
def vcr_config():
    """vcrpy 默认配置 — 过滤 API key，cassettes 落 tests/cassettes/."""
    return {
        "filter_headers": ["authorization", "x-api-key"],
        "filter_query_parameters": ["api_key"],
        "record_mode": "once",  # 没 cassette 才录，有就重放
        "match_on": ["method", "scheme", "host", "port", "path", "body"],
    }


@pytest.fixture
def cassette_dir():
    return Path(__file__).parent / "cassettes"
```

- [ ] **Step 2: 写 `tests/test_integration_vcr.py`**

```python
"""5 个真实问句的 vcr 集成测试 — 默认重放，需要更新时 export VCR_RECORD_MODE=all."""
from __future__ import annotations

import os
from pathlib import Path

import pytest


pytestmark = pytest.mark.integration


# 5 题（4 A 路径 + 1 C 路径）
INTEGRATION_QUERIES = [
    ("today_overdue", "今年三月份消费贷不良率", "A", "overdue_rate_m3"),
    ("balance", "在贷余额", "A", "principal_balance"),
    ("approval_rate", "上个月审批通过率", "A", "approval_rate"),
    ("new_loan", "Q1 消费贷新增放款金额", "A", "new_loan_amount"),
    ("free_query", "30 岁以下客户多少", "C", None),
]


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "x.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.fixture(scope="module")
def vector_store(tmp_path_factory):
    from xs_abi.llm.embedding import get_embedder, reset_embedder
    from xs_abi.llm.vector_store import VectorStore
    from xs_abi.semantic.loader import load_directory
    reset_embedder()
    persist = tmp_path_factory.mktemp("chroma") / "store"
    store = VectorStore(persist_dir=persist, embedder=get_embedder())
    store.index_semantic_layer(load_directory(Path("semantic/models")))
    return store


@pytest.mark.parametrize("name,query,expected_path,expected_metric", INTEGRATION_QUERIES)
@pytest.mark.llm_real
@pytest.mark.asyncio
async def test_integration_vcr(name, query, expected_path, expected_metric,
                                built_db, vector_store, vcr_cassette):
    from xs_abi.agents.orchestrator import run_graph
    from xs_abi.llm.base import get_llm_client

    llm = get_llm_client()
    finals = []
    async for u in run_graph(query, db_path=built_db, llm=llm, vector_store=vector_store):
        if u.kind == "final_result":
            finals.append(u.payload)
        elif u.kind == "error":
            pytest.fail(f"orchestrator emitted error: {u.payload}")
    assert len(finals) == 1
    qr = finals[0]
    assert qr.path == expected_path
    if expected_metric is not None:
        assert qr.metric == expected_metric
```

- [ ] **Step 3: 在 `tests/conftest.py` 加 `vcr_cassette` fixture**

在 `conftest.py` 末尾追加：

```python
@pytest.fixture
def vcr_cassette(request, vcr_config, cassette_dir, monkeypatch):
    """按测试参数化生成 cassette 文件名；cassette 不存在时触发录制."""
    import vcr  # type: ignore

    cassette_dir.mkdir(parents=True, exist_ok=True)
    name = request.node.name.replace("[", "_").replace("]", "").replace("/", "_")
    cassette_path = cassette_dir / f"{name}.yaml"
    record_mode = os.environ.get("VCR_RECORD_MODE", "once")
    cfg = dict(vcr_config)
    cfg["record_mode"] = record_mode
    my_vcr = vcr.VCR(**cfg)
    with my_vcr.use_cassette(str(cassette_path)):
        yield cassette_path
```

并在 `tests/conftest.py` 顶部 import os：

```python
import os
```

- [ ] **Step 4: 录制 cassette（需要真 LLM_API_KEY）**

Run（首次）:
```bash
VCR_RECORD_MODE=once pytest tests/test_integration_vcr.py -m "llm_real and integration" -v
```

Expected: 首次会调真 API 录制 5 个 cassette 到 `tests/cassettes/test_integration_vcr_*.yaml`；二次跑全部重放（不调网络），耗时 < 10s。

> **Note：** 如本地暂无 LLM_API_KEY，跳过此 step；CI 默认 `-m 'not llm_real'` 不跑。

- [ ] **Step 5: 把 cassette 文件加入 git**

```bash
git add tests/cassettes/
git commit -m "test(integration): record vcr cassettes for 5 e2e queries"
```

- [ ] **Step 6: 提交集成测试**

```bash
git add tests/test_integration_vcr.py tests/conftest.py
git commit -m "test(integration): add vcr cassette playback for orchestrator"
```

---

## Task 15: 收尾 — README + UAT 手动测试

**Files:**
- Modify: `README.md`
- Create: `docs/superpowers/notes/2026-04-30-phase3-uat.md`（UAT 记录文档）

- [ ] **Step 1: 跑全套 pytest（mock 模式）**

Run: `pytest -v`
Expected: 全绿（≥ 130 个；slow 与 llm_real 默认跳过）。

- [ ] **Step 2: 启动 web 服务做手动 UAT**

```bash
xs-abi build  # 如未建库
xs-abi web --port 8080
```

浏览器打开 `http://localhost:8080`，依次输入下列 10 题，记录每题：① 走 A 还是 C 路径 ② SQL 是否正确 ③ 图表类型是否合理 ④ 7 步轨迹是否完整。

**A 路径预期命中**：

1. "看一下今年三月份消费贷的不良率"
2. "渠道级 M3+ 趋势"
3. "在贷余额按产品类型拆"
4. "上个月审批通过率"
5. "Q1 消费贷新增放款金额"
6. "信用卡 M3+"

**C 路径自由生成**：

7. "上周二 vs 上周一审批通过率差多少"
8. "AUTO 客户里 30 岁以下的占比"

**应失败 / C 路径退化**：

9. "客户老王的贷款情况"（PII，应 Linker 拒）
10. "今天天气如何"（无关，应 Linker 拒或 Composer 报错）

- [ ] **Step 3: 写 UAT 记录 `docs/superpowers/notes/2026-04-30-phase3-uat.md`**

格式：

```markdown
# Phase 3 UAT 记录（2026-04-30）

## 测试环境
- LLM: deepseek-chat (api.deepseek.com)
- Embedding: bge-m3 cpu
- DB: duckdb/xs_abi.duckdb（manifest 2026-03-31 快照）

## 通过情况

| # | 问题 | 路径 | SQL 正确 | 图表 | 备注 |
|---|---|---|---|---|---|
| 1 | 今年三月份消费贷不良率 | A | ✓ | kpi | |
| 2 | 渠道级 M3+ 趋势 | A | ✓ | line | |
| ... | | | | | |

## 验收结果
- A 路径命中 ≥ 7 / 10：是 / 否
- C 路径生成 SQL 语法 parse 通过：是 / 否
- 端到端 P50：__ s
- 端到端 P95：__ s

## 未达验收的项目
- ...

## 待调（Phase 4 候补）
- ...
```

- [ ] **Step 4: 更新 README.md**

在 `README.md` 末尾追加 Phase 3 章节（如 README 不存在就创建一个最简版）：

```markdown
## Phase 3 — Real LLM + LangGraph

### 配置 LLM 与 Embedding

复制 `.env.example` 为 `.env`，填入 LLM_API_KEY 与 LLM_BASE_URL（DeepSeek / Kimi / OpenAI / 内部网关任一）。

```bash
cp .env.example .env
# 编辑 .env：填 LLM_API_KEY=sk-xxx，LLM_BASE_URL=https://api.deepseek.com/v1
```

### bge-m3 离线模型（首次启动 ~1.3GB 下载）

Embedding 模型默认 `BAAI/bge-m3`，首次启动时 sentence-transformers 自动从 HuggingFace 下载到 `~/.cache/huggingface/`。

如内网无法访问 HuggingFace：

```bash
# 在有网机器上预下载
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"
# 把 ~/.cache/huggingface/hub/models--BAAI--bge-m3/ 拷到目标机
```

### 启动

```bash
xs-abi build         # 生成 mock DuckDB（约 30s）
xs-abi web --port 8080
```

打开 `http://localhost:8080`，输入"今年三月份消费贷不良率"试一下。

### 测试模式

- `pytest`（默认）：全 mock LLM，秒级跑全套（包括 ChromaDB 用 MockEmbedder）
- `pytest -m slow`：真 bge-m3 加载（首次下载）
- `pytest -m llm_real`：跑 vcr cassette 重放，需要 `tests/cassettes/`
- `VCR_RECORD_MODE=all pytest -m llm_real`：用真 API 重新录 cassette
```

- [ ] **Step 5: 提交**

```bash
git add README.md docs/superpowers/notes/2026-04-30-phase3-uat.md
git commit -m "docs(phase3): add UAT records and README startup guide"
```

- [ ] **Step 6: 最终全套测试 + push**

```bash
pytest -v
```

Expected: 全绿。

```bash
git log --oneline -20
```

Expected: 看到 Phase 3 的 ~16 次提交，逐 task 一次。

---

## 验收清单（Phase 3 完成）

- [ ] `pytest -v` 全绿（mock LLM，≥ 130 个）
- [ ] `pytest -m llm_real -v` 5 cassette 重放通过
- [ ] `xs-abi web` 启动后浏览器可见真实 7 步 agent 进度（真耗时 / 真 prompt / 真输出）
- [ ] 10 题 UAT 记录文档存在，A 路径 ≥ 7 题通过
- [ ] `.env.example` 含 LLM_BASE_URL/KEY/MODEL/TIMEOUT/EMBEDDING_*
- [ ] 前端文件 `xs_abi/app/components/*.py` 零改动
- [ ] `xs_abi/llm/` 与 `xs_abi/agents/` 子包存在
- [ ] LangGraph topology 在 Composer 后留有插 Validator 的位置（`g.add_edge("composer", "executor")` 一行改为 `add_node("validator")` 即可，不需要 refactor）
