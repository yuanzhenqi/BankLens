"""E2E smoke test using NiceGUI's User testing harness.

确认核心闭环：打开 → 看到空态 → 点推荐 chip → 看到结果.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from xs_abi.app.main import _build_page  # noqa: F401  registers @ui.page("/") on import


@pytest.fixture(scope="session", autouse=True)
def _ensure_db():
    """E2E 测试需要真实 DuckDB 文件存在."""
    from xs_abi.data.build import build
    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        build(Path("semantic/config/seed.yml"), db_path, seed=42)


@pytest.fixture
async def user() -> AsyncGenerator[User, None]:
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
