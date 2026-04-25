"""初始空态：用户还没问任何问题."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.theme import COLORS


def empty_state(on_submit: Callable[[str], None]) -> None:
    """渲染初始空态. on_submit(query_text) 由父组件提供."""
    with ui.column().classes("w-full h-full items-center justify-center gap-3").style(
        f"background: {COLORS['bg_alt']};"
    ):
        ui.icon("chat", size="48px").style(f"color: {COLORS['text_dim2']};")
        ui.label("问点什么？").style(
            f"font-size: 16px; font-weight: 500; color: {COLORS['text']};"
        )
        ui.label("用自然语言查 12 张银行表，30 个指标").style(
            f"font-size: 12px; color: {COLORS['text_dim']};"
        )

        # 输入框
        input_box = (
            ui.input(placeholder="例如：消费贷 M3+ 趋势按月看")
            .props("outlined dense autofocus")
            .style("width: 480px; margin-top: 12px;")
            .on("keydown.enter", lambda e: _submit(input_box, on_submit))
        )

        # 推荐 chip 行
        with ui.row().classes("gap-2 mt-3"):
            for label in [
                "📊 消费贷 M3+ 趋势",
                "💰 在贷余额",
                "✅ 审批通过率",
            ]:
                (
                    ui.chip(label, color="white")
                    .props("outline clickable")
                    .style(f"border-color: {COLORS['border']};")
                    .on("click", lambda l=label: on_submit(l))
                )


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""
