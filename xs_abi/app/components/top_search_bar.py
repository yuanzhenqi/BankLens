"""主区顶部 sticky 输入框 — Phase 4n Option B.

替换之前左下角小输入框（不够醒目）+ 居中收紧后视觉对齐
顶部条；中间放大输入 + 提问按钮。回车 / 点击均触发 on_submit (reset_and_start).
"""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.theme import COLORS


def top_search_bar(on_submit: Callable[[str], None]) -> None:
    """渲染顶部 sticky search bar."""
    with ui.row().classes(
        "w-full items-center justify-center"
    ).style(
        f"position: sticky; top: 0; z-index: 50; "
        f"background: {COLORS['bg']}; "
        f"border-bottom: 1px solid {COLORS['border']}; "
        f"box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04); "
        f"padding: 10px 16px; "
        f"flex: 0 0 auto;"
    ):
        with ui.row().classes("items-center gap-2 w-full").style(
            "max-width: 800px;"
        ):
            ui.icon("chat_bubble_outline").style(
                f"color: {COLORS['primary']}; font-size: 22px;"
            )

            inp = (
                ui.input(
                    placeholder=(
                        "问点什么... 试试『消费贷不良率』/『各产品 D7+ 首逾率』"
                        "/『放款情况按渠道』"
                    ),
                )
                .props("outlined dense")
                .classes("flex-1")
                .style(f"font-size: 14px; background: white;")
            )

            def _send() -> None:
                text = (inp.value or "").strip()
                if not text:
                    return
                on_submit(text)
                inp.value = ""

            inp.on("keydown.enter", _send)
            ui.button("提问", on_click=_send).props(
                "color=primary unelevated"
            ).style(
                "min-width: 80px; height: 36px; font-size: 13px; "
                "border-radius: 6px;"
            )
