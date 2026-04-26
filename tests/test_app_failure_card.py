"""failure_card 组件 — 主区失败态显示."""
from __future__ import annotations

import pytest
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from xs_abi.app.api import AgentStep
from xs_abi.app.components.failure_card import failure_card
from xs_abi.app.state import AppState


async def test_failure_card_shows_error_message():
    state = AppState()
    state.error_message = "LLM 超时"

    def _page():
        failure_card(state)

    async with user_simulation(root=_page) as u:
        await u.open("/")
        await u.should_see("查询失败")
        await u.should_see("LLM 超时")


async def test_failure_card_shows_failed_agent_name():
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


async def test_failure_card_handles_none_message_gracefully():
    state = AppState()
    state.error_message = None  # 不应该来到这里，但容错

    def _page():
        failure_card(state)

    async with user_simulation(root=_page) as u:
        await u.open("/")
        await u.should_see("未知错误")
