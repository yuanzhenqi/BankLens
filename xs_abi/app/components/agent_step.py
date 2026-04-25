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
