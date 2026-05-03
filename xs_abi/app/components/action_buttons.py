"""结果区右上角 action buttons — ⭐收藏 / 📤导出 / 📋复制 SQL."""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS


def action_buttons(state: Any) -> None:
    """渲染 4 个 action 按钮（⭐ 📤 📋 💬）.

    M1 仅放骨架，⭐ 在 M2 接 favorite_store；📤 📋 在 M5 接逻辑；💬 在 M4 触发底部输入聚焦。
    """
    with ui.row().classes("items-center gap-1"):
        ui.button("⭐", on_click=lambda: ui.notify("收藏功能 M2 实施", type="info")) \
            .props("flat dense").tooltip("收藏此查询")
        ui.button("📤", on_click=lambda: ui.notify("CSV 导出 M5 实施", type="info")) \
            .props("flat dense").tooltip("导出 CSV")
        ui.button("📋", on_click=lambda: ui.notify("复制 SQL M5 实施", type="info")) \
            .props("flat dense").tooltip("复制 SQL")
