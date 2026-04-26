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
