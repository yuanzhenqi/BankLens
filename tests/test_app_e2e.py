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

    try:
        with patch("xs_abi.app.api._get_llm_client", side_effect=_mk_mock), \
             patch("xs_abi.app.api._get_vector_store", return_value=store):
            yield
    finally:
        store.close()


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
    await user.should_see("📊 今年三月份消费贷的不良率")
    user.find("📊 今年三月份消费贷的不良率").click()
    # 等待结果（最多重试 30 次）
    await user.should_see("命中治理指标", retries=30)
