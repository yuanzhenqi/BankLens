"""Loading 中间区 — 展示当前问题 + agent pipeline 进度.

Phase 4n S6 引入；R2 重构后复用 agent_pipeline.render_pipeline。
"""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.agent_pipeline import render_pipeline
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def loading_view(state: AppState) -> None:
    """渲染 loading 中间区."""
    with ui.column().classes("w-full h-full items-center justify-center gap-4 px-8"):
        with ui.column().classes("items-center gap-1"):
            ui.label("🔍 正在分析").style(
                f"font-size: 12px; color: {COLORS['text_dim']};"
            )
            ui.label(f"「{state.current_query or '...'}」").style(
                f"font-size: 18px; font-weight: 600; color: {COLORS['text']};"
                f"max-width: 720px; text-align: center;"
            )

        ui.spinner(size="32px", color="primary")

        with ui.column().classes("gap-1").style(
            f"min-width: 380px; padding: 12px 16px;"
            f"background: {COLORS['surface_2']}; border-radius: 8px;"
            f"border: 1px solid {COLORS['border']};"
        ):
            render_pipeline(state.agent_steps, show_duration=True)
