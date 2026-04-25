"""SQL 高亮显示. NiceGUI 的 ui.code 已自带 highlight.js."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.api import QueryResult
from xs_abi.app.theme import COLORS


def result_sql(result: QueryResult) -> None:
    """显示生成的 SQL + 路径徽标 + 复制按钮."""
    with ui.row().classes("w-full items-center gap-2 mb-2"):
        path_label = "A 路径 · 治理指标" if result.path == "A" else "C 路径 · 自由生成"
        path_color = COLORS["success"] if result.path == "A" else COLORS["warning"]
        (
            ui.label(path_label)
            .style(
                f"font-size: 11px; padding: 2px 8px; border-radius: 4px; "
                f"color: white; background: {path_color};"
            )
        )
        ui.space()
        (
            ui.button("📋 复制", on_click=lambda: ui.run_javascript(
                f'navigator.clipboard.writeText({result.sql!r})'
            ))
            .props("flat dense")
            .style("font-size: 11px;")
        )

    ui.code(result.sql, language="sql").classes("w-full").style(
        "font-size: 11px; max-height: 320px; overflow: auto;"
    )
