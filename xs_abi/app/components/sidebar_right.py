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
