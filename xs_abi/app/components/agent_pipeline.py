"""共享 Pipeline 渲染（Phase 4n R2/R3）.

供 loading_view / sidebar_right / failure_card 三处复用 — 同一套 6 步 + icon。
icon 状态: ✓ 完成 / ⟳ 进行中 / ⏳ 待执行 / ✗ 失败。
"""
from __future__ import annotations

from typing import Iterable

from nicegui import ui

from xs_abi.app.api import AgentStep
from xs_abi.app.theme import COLORS

PIPELINE_ORDER: list[tuple[str, str]] = [
    ("Planner", "解析意图"),
    ("Entity Linker", "匹配指标"),
    ("SQL Composer", "生成 SQL"),
    ("Validator", "校验 SQL"),
    ("Executor", "执行查询"),
    ("Viz Picker", "选图表"),
]


def _icon_color(step: AgentStep | None) -> tuple[str, str]:
    """返回 (icon, hex_color)。step=None 表示 pending。"""
    if step is None:
        return "⏳", COLORS["text_dim"]
    if step.status == "success":
        return "✓", COLORS["primary"]
    if step.status == "running":
        return "⟳", COLORS["primary"]
    if step.status == "failed":
        return "✗", COLORS["warning"]
    return "⏳", COLORS["text_dim"]


def render_pipeline(
    steps: Iterable[AgentStep],
    *,
    show_duration: bool = True,
    expand_failed: bool = False,
    compact: bool = False,
) -> None:
    """渲染 6 步 pipeline 行式视图.

    steps: 已执行的 AgentStep 列表（按 name 匹配 PIPELINE_ORDER 找位置）。
    show_duration: 完成的步骤显示 "· 245ms" 后缀。
    expand_failed: 失败步骤下方展开 detail（用于 failure_card）。
    compact: 更紧凑字号 + 行高（用于 sidebar 等窄区）。
    """
    by_name = {s.name: s for s in steps}
    font_size = "11px" if compact else "12px"
    label_min = "70px" if compact else "80px"

    for name, label in PIPELINE_ORDER:
        step = by_name.get(name)
        icon, color = _icon_color(step)
        suffix = ""
        summary = ""
        if step is not None:
            summary = step.summary
            if show_duration and step.status in ("success", "failed"):
                suffix = f" · {step.duration_ms}ms"
        elif step is None:
            summary = ""

        with ui.row().classes("w-full items-center gap-2").style(
            f"font-size: {font_size}; padding: 2px 0"
        ):
            ui.label(icon).style(
                f"color: {color}; font-size: 13px; min-width: 16px"
            )
            ui.label(label).style(
                f"color: {COLORS['text']}; min-width: {label_min}; font-weight: 500"
            )
            ui.label(summary).style(
                f"color: {COLORS['text_dim']}; flex: 1;"
                f"overflow: hidden; text-overflow: ellipsis; white-space: nowrap"
            )
            if suffix:
                ui.label(suffix).style(
                    f"color: {COLORS['text_dim']}; font-size: 10px"
                )

        if expand_failed and step is not None and step.status == "failed":
            with ui.column().classes("w-full pl-6 gap-1").style(
                f"font-size: 11px; color: {COLORS['warning']}; "
                f"background: {COLORS['warning_bg']}; padding: 6px 8px; "
                f"border-radius: 4px; margin-top: 2px"
            ):
                if step.detail:
                    import json
                    detail_str = json.dumps(
                        step.detail, ensure_ascii=False, indent=2,
                    )[:600]
                    ui.label(detail_str).style(
                        "white-space: pre-wrap; font-family: monospace; "
                        "font-size: 10px"
                    )
