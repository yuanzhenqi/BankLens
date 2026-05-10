"""主区 Tab 容器：表格 / 图表 / SQL — Phase 4j T4 feed 流多卡循环."""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.components.result_chart import result_chart
from xs_abi.app.components.result_sql import result_sql
from xs_abi.app.components.result_table import result_table
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def _render_action_bar_above_result(state: AppState) -> None:
    """T2: heatmap/kpi_bundle 路径的 contextual 控件栏（quick_action_bar）.

    从 result.parsed_intent 恢复 ParsedIntent（若 state 上还没有），
    再渲染快捷切换控件条。没有合适控件时 quick_action_bar 自己 no-op。
    """
    layer = getattr(state, "semantic_layer", None)
    if not layer:
        return

    from xs_abi.agents.state import ParsedIntent
    from xs_abi.app.components.quick_action_bar import quick_action_bar

    if state.parsed_intent is None:
        raw = getattr(state.result, "parsed_intent", None)
        if isinstance(raw, dict):
            try:
                state.parsed_intent = ParsedIntent(**raw)
            except Exception:  # noqa: BLE001
                pass
        elif isinstance(raw, ParsedIntent):
            state.parsed_intent = raw

    async def _on_apply(action) -> None:
        if hasattr(state, "on_quick_action") and state.on_quick_action:
            await state.on_quick_action(action.intent, action.label)
        else:
            ui.notify(f"未连接到 orchestrator: {action.label}", type="warning")

    quick_action_bar(state, layer, _on_apply)


def _render_action_buttons_row(state: AppState) -> None:
    """T2: heatmap/kpi_bundle 路径的 ⭐📤📋 action 按钮行（无 tab 时独立一行）."""
    with ui.row().classes("w-full items-center px-4 py-2 border-b").style(
        f"background: {COLORS['surface_2']};"
    ):
        ui.space()
        from xs_abi.app.components.action_buttons import action_buttons
        action_buttons(state)


def _render_follow_up_input(state: AppState) -> None:
    """底部小输入框 — LLM 兜底（multi-turn 长尾）."""
    with ui.row().classes("w-full items-center gap-2 p-2 border-t").style(
        f"background: {COLORS['bg']}"
    ):
        ui.icon("chat").style(f"color:{COLORS['text_dim']}")
        inp = ui.input(
            placeholder="继续问...（如 '看下这群客户的 vintage'）",
        ).classes("flex-1").props("dense outlined").style("font-size:13px")

        async def _on_send():
            if not inp.value:
                return
            new_query = inp.value
            inp.value = ""
            if hasattr(state, "trigger_query_with_context") and state.trigger_query_with_context:
                await state.trigger_query_with_context(new_query)
            else:
                ui.notify(f"长尾兜底未接通: {new_query}", type="info")

        inp.on("keydown.enter", _on_send)
        ui.button("发送", on_click=_on_send).props("color=primary dense flat")


def _render_kpi_bundle_details(result: Any) -> None:
    """KPI bundle 的'📋 查看明细数据'展开（从原 result_view 抽出）."""
    with ui.expansion("📋 查看明细数据", icon="table_chart").classes("w-full"):
        from xs_abi.app.components.kpi_bundle_view import (
            group_bundle_by_first_col, merge_group_rows,
        )
        from xs_abi.app.components.result_table import build_aggrid_config

        groups = group_bundle_by_first_col(result.kpi_bundle)
        for first_col, entries in groups.items():
            if first_col == "__single_row__":
                for entry in entries:
                    ui.label(entry.get("metric_label") or entry.get("metric", "?")).style(
                        f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                    )
                    cols = entry.get("columns", [])
                    rows = entry.get("rows", [])
                    cfg = build_aggrid_config(cols, rows, column_labels=entry.get("column_labels"))
                    cfg["domLayout"] = "normal"
                    h = min(40 + len(rows) * 36, 200)
                    ui.aggrid(cfg).classes("w-full xs-emerald-grid").style(
                        f"height: {h}px"
                    )
                continue
            if len(entries) >= 2:
                # 合并表标题用中文 label（如有），无则原 metric name
                merged_label = " + ".join(
                    e.get("metric_label") or e.get("metric", "?") for e in entries
                )
                first_col_label = (entries[0].get("column_labels") or {}).get(first_col, first_col)
                ui.label(f"按 {first_col_label} 合并: {merged_label}").style(
                    f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                )
                cols, row_dicts_orig = merge_group_rows(entries)
                rows_as_lists = [[d.get(c) for c in cols] for d in row_dicts_orig]
                # 合并表的 column_labels：第一 entry 的 labels 作基础（时间列有 label）
                merged_col_labels = dict(entries[0].get("column_labels") or {})
                cfg = build_aggrid_config(cols, rows_as_lists, column_labels=merged_col_labels or None)
                cfg["domLayout"] = "normal"
                ui.aggrid(cfg).classes("w-full xs-emerald-grid").style("height: 360px;")
            else:
                entry = entries[0]
                ui.label(entry.get("metric_label") or entry.get("metric", "?")).style(
                    f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                )
                cols = entry.get("columns", [])
                rows = entry.get("rows", [])
                cfg = build_aggrid_config(cols, rows, column_labels=entry.get("column_labels"))
                cfg["domLayout"] = "normal"
                ui.aggrid(cfg).classes("w-full xs-emerald-grid").style("height: 360px;")
        # error metric 末尾标注
        error_entries = [e for e in result.kpi_bundle if "error" in e]
        for entry in error_entries:
            ui.label(
                f"⚠ {entry.get('metric', '?')}: {entry['error']}"
            ).style(f"color: {COLORS['warning']}; margin-top: 4px; font-size: 12px;")


def _render_single_result_card(
    state: AppState, result: Any, is_latest: bool, idx: int = 0,
) -> None:
    """渲染单个 result card.

    is_latest=True 时渲染 quick_action_bar / action_buttons（历史卡只读）。
    """
    border_color = COLORS["accent"] if is_latest else COLORS["border"]
    with ui.card().classes("w-full mb-3").style(
        f"border-left: 3px solid {border_color}; border-radius: 6px;"
    ):
        # query header
        with ui.column().classes("w-full p-4 gap-2").style(
            f"background: {COLORS['bg']}; border-bottom: 1px solid {COLORS['border']};"
        ):
            ui.label(f"用户提问 #{idx + 1}").style(
                f"font-size: 11px; color: {COLORS['text_dim']};"
            )
            # Phase 4n R1: 历史卡也显示真实问句（QueryResult.query），不再 "历史 #N" 占位
            historical_query = getattr(result, "query", "") or f"（历史 #{idx + 1}）"
            label_text = state.current_query if is_latest else historical_query
            ui.label(label_text).style(f"font-size: 14px; color: {COLORS['text']};")
            if result.certified:
                ui.label(f"✓ 命中治理指标 · {result.metric} · certified").style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['success_bg']}; color: {COLORS['success']}; "
                    f"width: fit-content;"
                )
            else:
                ui.label("⚠️ C 路径 · 仅供参考").style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['warning_bg']}; color: {COLORS['warning']}; "
                    f"width: fit-content;"
                )

        # heatmap 路径
        if result.chart_type == "heatmap":
            if is_latest:
                _render_action_bar_above_result(state)
                _render_action_buttons_row(state)
            from xs_abi.app.components.vintage_view import vintage_view
            vintage_view(result)
            with ui.expansion("查看 SQL", icon="code").classes("w-full"):
                result_sql(result)
            return

        # KPI bundle 路径
        if getattr(result, "kpi_bundle", None) and len(result.kpi_bundle) > 1:
            if is_latest:
                _render_action_bar_above_result(state)
                _render_action_buttons_row(state)
            from xs_abi.app.components.kpi_bundle_view import kpi_bundle_view
            kpi_bundle_view(result)
            _render_kpi_bundle_details(result)
            with ui.expansion("查看 SQL", icon="code").classes("w-full"):
                result_sql(result)
            return

        # 标准 tabs 路径
        if is_latest:
            _render_action_bar_above_result(state)
            # Phase 4o S5: 多维数据加 "🔀 按 X 拆开" toggle chip
            _maybe_render_facet_toggle(state, result)

        with ui.row().classes("w-full items-center gap-2 px-4 border-b").style(
            f"background: {COLORS['surface_2']};"
        ):
            with ui.tabs().classes("flex-none") as tabs:
                tab_table = ui.tab("📊 数据")
                tab_chart = ui.tab("📈 图表")
                tab_sql = ui.tab("📝 SQL")
            ui.space()
            if is_latest:
                from xs_abi.app.components.action_buttons import action_buttons
                action_buttons(state)

        # Phase 4o S5: facet_mode 时拆 small multiples 替换数据/图表
        if is_latest and state.facet_mode and _is_facetable(result):
            from xs_abi.app.components.multi_facet_view import multi_facet_view
            with ui.tab_panels(tabs, value=tab_table).classes("w-full p-4 flex-1"):
                with ui.tab_panel(tab_table):
                    multi_facet_view(result, facet_dim_index=1)
                with ui.tab_panel(tab_chart):
                    multi_facet_view(result, facet_dim_index=1)
                with ui.tab_panel(tab_sql):
                    result_sql(result)
            return

        with ui.tab_panels(tabs, value=tab_table).classes("w-full p-4 flex-1"):
            with ui.tab_panel(tab_table):
                result_table(result)
            with ui.tab_panel(tab_chart):
                result_chart(result)
            with ui.tab_panel(tab_sql):
                result_sql(result)


def _is_facetable(result: Any) -> bool:
    """3 列 [time, dim, metric] 且 dim 唯一值 ∈ [2, 12] 适合 facet."""
    from xs_abi.app.components.result_table import is_pivotable
    return is_pivotable(result.columns, result.rows)


def _maybe_render_facet_toggle(state: AppState, result: Any) -> None:
    """Phase 4o S5: 在控件区下方加 facet toggle chip（仅 facetable 时显示）."""
    if not _is_facetable(result):
        return
    dim_col = result.columns[1]
    column_labels = getattr(result, "column_labels", None) or {}
    dim_label = column_labels.get(dim_col, dim_col)
    chip_label = (
        f"📊 合并显示" if state.facet_mode
        else f"🔀 按 {dim_label} 拆开"
    )

    def _toggle() -> None:
        state.facet_mode = not state.facet_mode
        state.facet_dim = dim_col
        if callable(getattr(state, "refresh", None)):
            state.refresh()

    with ui.row().classes("w-full items-center px-4 py-2").style(
        f"background: {COLORS['surface_2']}; "
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.label("视图：").style(
            f"font-size: 12px; color: {COLORS['text_dim']};"
        )
        ui.button(chip_label, on_click=_toggle).props(
            "flat dense"
        ).classes("rounded-full px-3 py-1").style(
            f"font-size: 12px; "
            f"border: 1px solid {COLORS['primary']}; "
            f"color: {COLORS['primary']}; "
            f"background: white;"
        )


def result_view(state: AppState) -> None:
    """渲染 feed 流 — 多个 result card，最新在底部.

    feed > MAX_VISIBLE 时，最早的折叠成"📜 查看较早结果".
    MAX_VISIBLE 由 settings.feed.max_cards 控制（默认 5）.
    """
    if not state.results:
        return

    n = len(state.results)
    try:
        from xs_abi.app.services.settings_store import get_settings
        MAX_VISIBLE = get_settings().feed.max_cards
    except Exception:  # noqa: BLE001
        MAX_VISIBLE = 5

    if n > MAX_VISIBLE:
        older = state.results[: n - MAX_VISIBLE]
        visible = state.results[n - MAX_VISIBLE :]
        with ui.expansion(
            f"📜 查看较早 {len(older)} 条结果", icon="history",
        ).classes("w-full mb-2"):
            for i, r in enumerate(older):
                _render_single_result_card(state, r, is_latest=False, idx=i)
    else:
        visible = state.results

    # 渲染可见卡
    base_idx = max(0, n - MAX_VISIBLE)
    for i, r in enumerate(visible):
        global_idx = base_idx + i
        is_latest = global_idx == n - 1
        _render_single_result_card(state, r, is_latest=is_latest, idx=global_idx)

    # 全局底部"继续问"输入框（不每个 card 一个）
    _render_follow_up_input(state)
