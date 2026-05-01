"""数据字典页 /dictionary —— 树状展示全语义层 metric/dim/business_rules."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS
from xs_abi.semantic.loader import load_directory


def _matches_query(metric: Any, query: str) -> bool:
    """metric 名/label/同义词任一含 query → match。query 空 → match all."""
    if not query:
        return True
    q = query.lower().strip()
    if q in metric.name.lower():
        return True
    if q in metric.label.lower():
        return True
    if any(q in syn.lower() for syn in (metric.synonyms or [])):
        return True
    return False


def render_dictionary() -> None:
    """渲染 /dictionary 页面."""
    layer = load_directory(Path("semantic/models"))

    state = {"selected_metric": None, "search": ""}
    detail_area = ui.column().classes("w-full p-4")

    def _refresh_detail():
        detail_area.clear()
        with detail_area:
            m = state["selected_metric"]
            if m is None:
                ui.label("从左侧选择 metric 查看详情").style(
                    f"color: {COLORS['text_dim']};"
                )
                return
            ui.label(m.label).style(
                f"font-size: 20px; font-weight: bold; color: {COLORS['text']};"
            )
            ui.label(f"name: {m.name} | type: {m.type}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px;"
            )
            ui.separator()
            if m.description:
                ui.label(m.description).style(f"color: {COLORS['text']};")
            if m.synonyms:
                ui.label(f"同义词: {', '.join(m.synonyms)}").style(
                    f"color: {COLORS['text_dim']}; font-size: 12px;"
                )
            ui.separator()
            ui.label("SQL").style("font-weight: bold; margin-top: 8px;")
            if m.type == "simple" and m.sql:
                ui.code(m.sql, language="sql").classes("w-full")
            elif m.type == "ratio" and m.numerator and m.denominator:
                ui.label("分子:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.numerator.sql, language="sql").classes("w-full")
                ui.label("分母:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.denominator.sql, language="sql").classes("w-full")
            elif m.type == "cohort":
                ui.label(f"sql_template: {m.sql_template}").style(
                    f"color: {COLORS['text_dim']};"
                )
                ui.label(f"requires_params: {m.requires_params}").style(
                    f"color: {COLORS['text_dim']};"
                )
            ui.separator()
            ui.label("valid_dimensions").style("font-weight: bold; margin-top: 8px;")
            ui.label(", ".join(m.valid_dimensions) or "—")
            if m.business_rules:
                ui.separator()
                ui.label("business_rules").style("font-weight: bold; margin-top: 8px;")
                for rule in m.business_rules:
                    ui.label(f"• {rule}").style(f"color: {COLORS['text']};")
            ui.separator()
            owner = m.owner or "—"
            certified_str = "✓ certified" if m.certified else "✗ not certified"
            ui.label(f"{certified_str} | version: {m.version} | owner: {owner}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px; margin-top: 8px;"
            )

    def _on_select(metric):
        state["selected_metric"] = metric
        _refresh_detail()

    # 顶部
    with ui.row().classes("w-full items-center gap-3 p-3").style(
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.icon("library_books", size="24px").style(f"color: {COLORS['primary']};")
        ui.label("数据字典").style(
            f"font-size: 18px; font-weight: bold; color: {COLORS['text']};"
        )
        ui.link("← 返回查询", "/").classes("ml-4")

    with ui.row().classes("w-full"):
        # 左侧树（含搜索）
        with ui.column().classes("w-72 p-2 gap-2 overflow-auto").style(
            f"border-right: 1px solid {COLORS['border']}; height: calc(100vh - 64px);"
        ):
            tree_area = ui.column().classes("w-full gap-1")

            def _refresh_tree():
                tree_area.clear()
                with tree_area:
                    for d in layer.domains:
                        matched_metrics = [
                            m for m in d.metrics
                            if _matches_query(m, state["search"])
                        ]
                        if not matched_metrics and state["search"]:
                            continue
                        ui.label(f"{d.domain} ({len(matched_metrics)})").style(
                            f"font-weight: bold; color: {COLORS['text']}; "
                            f"margin-top: 8px;"
                        )
                        for m in matched_metrics:
                            (
                                ui.button(
                                    f"  • {m.name}",
                                    on_click=lambda metric=m: _on_select(metric),
                                )
                                .props("flat dense no-caps align=left")
                                .classes("w-full justify-start")
                                .style("font-size: 12px;")
                            )

            def _on_search(e):
                state["search"] = e.value
                _refresh_tree()

            ui.input(
                placeholder="搜 metric / 同义词",
                on_change=_on_search,
            ).props("dense outlined").classes("w-full")

            _refresh_tree()

        # 主区详情面板
        detail_area.classes("flex-1")

    _refresh_detail()
