"""结果顶部 contextual 控件栏 — segmented / chips / toggle."""
from __future__ import annotations

from typing import Any, Callable

from nicegui import ui

from xs_abi.app.services.quick_actions import QuickAction, derive_actions
from xs_abi.app.theme import COLORS


_GROUP_ICONS = {
    "阈值": "⏱",
    "分段": "📐",
    "粒度": "📅",
    "产品": "🎯",
    "维度": "🔀",
}

_SEGMENTED_GROUPS = {"阈值", "分段", "粒度"}  # 这些用 segmented 风格
# 其他 (产品, 维度) 用 chip 风格


def quick_action_bar(
    state: Any,
    layer: Any,
    on_apply: Callable[[QuickAction], Any],
) -> None:
    """渲染结果顶部 contextual 控件栏。

    state: AppState（含 result + parsed_intent）
    layer: SemanticLayer（用于查 metric 元数据）
    on_apply: 控件被点击时的回调（接收 QuickAction）
    """
    if not getattr(state, "result", None):
        return

    result = state.result
    metric_name = result.metric or ""
    intent = getattr(state, "parsed_intent", None)
    if intent is None:
        intent = getattr(result, "parsed_intent", None)
    if not intent or not metric_name:
        return

    actions = derive_actions(intent, metric_name, layer)
    if not actions:
        return

    # 按 group 分组，保留声明顺序
    groups: dict[str, list[QuickAction]] = {}
    for a in actions:
        groups.setdefault(a.group, []).append(a)

    with ui.column().classes("w-full gap-2 px-4 py-3 border-b").style(
        f"background: {COLORS['surface_2']};"
    ):
        for group_name, group_actions in groups.items():
            with ui.row().classes("items-center gap-2 flex-wrap"):
                ui.label(f"{_GROUP_ICONS.get(group_name, '•')} {group_name}").style(
                    f"color:{COLORS['text_dim']};font-size:12px;font-weight:600;min-width:60px"
                )
                if group_name in _SEGMENTED_GROUPS:
                    _render_segmented(group_actions, on_apply)
                else:
                    _render_chips(group_actions, on_apply)


def _render_segmented(actions: list[QuickAction], on_apply: Callable) -> None:
    """Segmented control 风格 — 紧贴一排，active 高亮."""
    with ui.row().classes("items-center gap-0 rounded overflow-hidden border").style(
        f"border-color: {COLORS['border']}"
    ):
        for act in actions:
            cls_active = "text-white"
            cls_inactive = "text-gray-600"
            cls = cls_active if act.is_active else cls_inactive
            bg = COLORS["primary"] if act.is_active else COLORS["bg"]
            ui.button(act.label, on_click=lambda a=act: on_apply(a)) \
                .props("flat dense") \
                .classes(f"px-3 py-1 {cls}") \
                .style(
                    f"font-size:13px;border-radius:0;"
                    f"background:{bg};"
                    + ("font-weight:600;" if act.is_active else "")
                )


def _render_chips(actions: list[QuickAction], on_apply: Callable) -> None:
    """Chip 风格 — 用 ui.button + 自定义 style 表达激活/未激活状态."""
    with ui.row().classes("items-center gap-1 flex-wrap"):
        for act in actions:
            cls = "text-emerald-700" if act.is_active else "text-gray-600"
            border_color = COLORS["primary"] if act.is_active else COLORS["border"]
            bg = COLORS["surface_2"] if act.is_active else COLORS["bg"]
            fw = "font-weight:600;" if act.is_active else ""
            ui.button(act.label, on_click=lambda a=act: on_apply(a)) \
                .props("flat dense") \
                .classes(f"rounded-full px-3 py-1 {cls}") \
                .style(
                    f"border:1px solid {border_color};"
                    f"background:{bg};"
                    f"font-size:12px;{fw}"
                )
