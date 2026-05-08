"""失败状态卡 — Phase 4n R3 重构为 pipeline 视图，✗ 高亮失败步骤 + 展开 detail."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.agent_pipeline import render_pipeline
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def failure_card(state: AppState) -> None:
    with ui.column().classes(
        "w-full h-full items-center justify-center gap-3 p-6"
    ):
        ui.label("⚠").style(f"font-size: 48px; color: {COLORS['danger']};")
        ui.label("查询失败").style(f"font-size: 16px; color: {COLORS['text']};")
        if state.current_query:
            ui.label(f"「{state.current_query}」").style(
                f"font-size: 13px; color: {COLORS['text_dim']};"
                f"max-width: 600px; text-align: center;"
            )
        ui.label(state.error_message or "未知错误").style(
            f"font-size: 13px; color: {COLORS['warning']}; "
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

        # R3: pipeline + ✗ 标失败步 + 展开 detail
        if state.agent_steps:
            with ui.column().classes("gap-1 mt-2").style(
                f"min-width: 380px; padding: 12px 16px;"
                f"background: {COLORS['surface_2']}; border-radius: 8px;"
                f"border: 1px solid {COLORS['border']};"
            ):
                ui.label("Agent Pipeline").style(
                    f"font-size: 11px; font-weight: 600;"
                    f"color: {COLORS['text_dim']}; text-transform: uppercase;"
                    f"margin-bottom: 4px"
                )
                render_pipeline(
                    state.agent_steps, show_duration=True, expand_failed=True,
                )
