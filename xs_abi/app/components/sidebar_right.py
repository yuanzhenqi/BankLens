"""右侧 Agent 轨迹 drawer 内容 — Phase 4n R2 pipeline icon 化 + M2 drawer 适配."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.agent_pipeline import render_pipeline
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def sidebar_right(state: AppState) -> None:
    """渲染右抽屉内容（外层 drawer 容器由 main.py 提供）."""
    with ui.row().classes("w-full justify-between items-center mb-3"):
        ui.label("🔍 AGENT 轨迹").style(
            f"font-size: 11px; font-weight: 600; "
            f"color: {COLORS['text_dim']}; text-transform: uppercase;"
        )
        if state.result:
            ui.label(
                f"{state.result.duration_ms}ms · {len(state.agent_steps)} 步"
            ).style(f"font-size: 10px; color: {COLORS['text_dim']};")

    if not state.agent_steps:
        ui.label("等待提问...").style(
            f"font-size: 11px; color: {COLORS['text_dim2']};"
        )
    else:
        render_pipeline(state.agent_steps, show_duration=True, compact=True)
