"""左侧栏：指标树 + 对话历史 + 输入框."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.api import get_metric_tree
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS, density


def sidebar_left(state: AppState, on_submit: Callable[[str], None]) -> None:
    """渲染左侧 240px 栏."""
    tree_data = get_metric_tree()

    with ui.column().classes("h-full p-3 gap-2 overflow-auto").style(
        f"width: {density['sidebar_left']}px; "
        f"background: {COLORS['bg_alt']}; "
        f"border-right: 1px solid {COLORS['border']};"
    ):
        # 数据字典入口
        (
            ui.link("📚 数据字典", "/dictionary")
            .style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['primary']}; "
                f"text-decoration: none; margin-bottom: 8px;"
            )
        )

        # 指标树
        (
            ui.label("📊 指标树")
            .style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['text_dim']}; "
                f"text-transform: uppercase; margin-bottom: 4px;"
            )
        )
        for domain in tree_data:
            with ui.expansion(domain["label"], value=True).classes("w-full").props("dense"):
                for metric in domain["metrics"]:
                    label = metric["label"] + (" ✓" if metric["certified"] else "")
                    (
                        ui.button(
                            label,
                            on_click=lambda m=metric: on_submit(m["label"]),
                        )
                        .props("flat dense align=left")
                        .classes("w-full")
                        .style(
                            f"font-size: 11px; color: {COLORS['text']}; "
                            f"justify-content: flex-start;"
                        )
                    )

        # 对话历史
        if state.history:
            (
                ui.label("💬 最近问过")
                .style(
                    f"font-size: 11px; font-weight: 600; "
                    f"color: {COLORS['text_dim']}; "
                    f"text-transform: uppercase; margin-top: 12px; margin-bottom: 4px;"
                )
            )
            for h in reversed(state.history):
                (
                    ui.button(h, on_click=lambda q=h: on_submit(q))
                    .props("flat dense align=left")
                    .classes("w-full")
                    .style(
                        f"font-size: 11px; color: {COLORS['text_dim']}; "
                        f"justify-content: flex-start;"
                    )
                )

        # 底部输入框
        ui.space()
        with ui.row().classes("w-full mt-2"):
            input_box = (
                ui.input(placeholder="问点什么... (Enter 提交)")
                .props("outlined dense")
                .classes("w-full")
                .style("font-size: 12px;")
            )
            input_box.on("keydown.enter", lambda: _submit(input_box, on_submit))


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""
