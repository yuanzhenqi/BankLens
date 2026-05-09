"""顶部 search bar — Phase 4n B + M7 移动端适配.

提供两个变体：
- top_search_bar(on_submit): 主区内 sticky 模式（早期版本，已不使用）
- top_search_bar_inline(on_submit): 嵌入 ui.header 的紧凑版（当前版本）
"""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.theme import COLORS


def top_search_bar_inline(on_submit: Callable[[str], None]) -> None:
    """ui.header 内嵌版 — 占满剩余 flex 空间，无 sticky 外壳."""
    with ui.row().classes("items-center gap-2").style(
        "flex: 1 1 auto; max-width: 720px; min-width: 0;"
    ):
        ui.icon("chat_bubble_outline").style(
            f"color: {COLORS['primary']}; font-size: 20px; flex: 0 0 auto;"
        )
        inp = (
            ui.input(
                placeholder="问点什么... 试试『消费贷不良率』/『各产品 D7+ 首逾率』",
            )
            .props("outlined dense")
            .classes("flex-1")
            .style(
                "font-size: 14px; background: white; min-width: 0;"
            )
        )

        def _send() -> None:
            text = (inp.value or "").strip()
            if not text:
                return
            on_submit(text)
            inp.value = ""

        inp.on("keydown.enter", _send)
        # 桌面：文字按钮 / 移动：icon 按钮
        ui.button("提问", on_click=_send).props(
            "color=primary unelevated dense"
        ).classes("gt-sm").style(
            "min-width: 64px; height: 32px; font-size: 13px; "
            "border-radius: 6px;"
        )
        ui.button(icon="send", on_click=_send).props(
            "color=primary unelevated round dense"
        ).classes("lt-md").style("flex: 0 0 auto;")


def top_search_bar(on_submit: Callable[[str], None]) -> None:
    """[Deprecated] 主区内 sticky 模式 — 保留兼容性，新代码请用 inline 版."""
    with ui.row().classes("w-full items-center justify-center").style(
        f"position: sticky; top: 0; z-index: 50; "
        f"background: {COLORS['bg']}; "
        f"border-bottom: 1px solid {COLORS['border']}; "
        f"box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04); "
        f"padding: 10px 16px; flex: 0 0 auto;"
    ):
        with ui.row().classes("items-center gap-2 w-full").style(
            "max-width: 800px;"
        ):
            ui.icon("chat_bubble_outline").style(
                f"color: {COLORS['primary']}; font-size: 22px;"
            )
            inp = (
                ui.input(placeholder="问点什么...")
                .props("outlined dense")
                .classes("flex-1")
                .style("font-size: 14px; background: white;")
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
