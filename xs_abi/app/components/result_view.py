"""主区 Tab 容器：表格 / 图表 / SQL."""
from __future__ import annotations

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


def result_view(state: AppState) -> None:
    """渲染主区结果（仅在 state.result 存在时调用）."""
    result = state.result
    if result is None:
        return

    # 顶部：用户提问 + 命中徽标
    with ui.column().classes("w-full p-4 gap-2").style(
        f"background: {COLORS['bg']}; border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.label("用户提问").style(
            f"font-size: 11px; color: {COLORS['text_dim']};"
        )
        ui.label(state.current_query).style(
            f"font-size: 14px; color: {COLORS['text']};"
        )
        if result.certified:
            (
                ui.label(f"✓ 命中治理指标 · {result.metric} · certified")
                .style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['success_bg']}; color: {COLORS['success']}; "
                    f"width: fit-content;"
                )
            )
        else:
            (
                ui.label("⚠️ C 路径 · 仅供参考")
                .style(
                    f"font-size: 11px; padding: 3px 8px; border-radius: 4px; "
                    f"background: {COLORS['warning_bg']}; color: {COLORS['warning']}; "
                    f"width: fit-content;"
                )
            )

    # Phase 4d: vintage chart 走专用 view（含切片器 + 视图 toggle）
    if result.chart_type == "heatmap":
        _render_action_bar_above_result(state)   # T2: contextual 控件栏
        _render_action_buttons_row(state)        # T2: ⭐📤📋 行
        from xs_abi.app.components.vintage_view import vintage_view
        vintage_view(result)
        # vintage view 自带视图切换；在主区下方提供 SQL 折叠面板
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        _render_follow_up_input(state)           # T2: 底部继续问
        return

    # Phase 4e: KPI bundle (多 metric) 走专用 grid 视图
    if getattr(result, "kpi_bundle", None) and len(result.kpi_bundle) > 1:
        _render_action_bar_above_result(state)   # T2: contextual 控件栏
        _render_action_buttons_row(state)        # T2: ⭐📤📋 行
        from xs_abi.app.components.kpi_bundle_view import kpi_bundle_view
        kpi_bundle_view(result)
        # 折叠面板：明细数据 + SQL（按第一列名分桶合并）
        with ui.expansion("📋 查看明细数据", icon="table_chart").classes("w-full"):
            from xs_abi.app.components.kpi_bundle_view import (
                group_bundle_by_first_col, merge_group_rows,
            )
            groups = group_bundle_by_first_col(result.kpi_bundle)
            for first_col, entries in groups.items():
                if first_col == "__single_row__":
                    # 单行 entries：每个独立小表（合并意义不大）
                    for entry in entries:
                        ui.label(entry.get("metric", "?")).style(
                            f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                        )
                        cols = entry.get("columns", [])
                        rows = entry.get("rows", [])
                        col_defs = [{"field": c, "headerName": c} for c in cols]
                        row_dicts = [
                            {c: r[i] for i, c in enumerate(cols) if i < len(r)}
                            for r in rows
                        ]
                        ui.aggrid({
                            "columnDefs": col_defs,
                            "rowData": row_dicts,
                            "domLayout": "normal",
                        }).classes("w-full")
                    continue
                # 多行同 first_col 桶
                if len(entries) >= 2:
                    # 合并为单表
                    metric_label = " + ".join(e.get("metric", "?") for e in entries)
                    ui.label(f"按 {first_col} 合并: {metric_label}").style(
                        f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                    )
                    cols, row_dicts = merge_group_rows(entries)
                    col_defs = [{"field": c, "headerName": c} for c in cols]
                    ui.aggrid({
                        "columnDefs": col_defs,
                        "rowData": row_dicts,
                        "domLayout": "normal",
                    }).classes("w-full").style("height: 360px;")
                else:
                    # 桶里只 1 个 metric（如 vintage 单独）→ 显示原始所有列
                    entry = entries[0]
                    ui.label(entry.get("metric", "?")).style(
                        f"font-weight: bold; color: {COLORS['text']}; margin-top: 8px;"
                    )
                    cols = entry.get("columns", [])
                    rows = entry.get("rows", [])
                    col_defs = [{"field": c, "headerName": c} for c in cols]
                    row_dicts = [
                        {c: r[i] for i, c in enumerate(cols) if i < len(r)}
                        for r in rows
                    ]
                    ui.aggrid({
                        "columnDefs": col_defs,
                        "rowData": row_dicts,
                        "domLayout": "normal",
                    }).classes("w-full").style("height: 360px;")
            # error metric 末尾标注
            error_entries = [e for e in result.kpi_bundle if "error" in e]
            for entry in error_entries:
                ui.label(
                    f"⚠ {entry.get('metric', '?')}: {entry['error']}"
                ).style(
                    f"color: {COLORS['warning']}; margin-top: 4px; font-size: 12px;"
                )
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        _render_follow_up_input(state)           # T2: 底部继续问
        return

    # Phase 4h M4: contextual 控件栏（query header 之后、tab 容器之上）
    layer = getattr(state, "semantic_layer", None)
    if layer:
        from xs_abi.agents.state import ParsedIntent
        from xs_abi.app.components.quick_action_bar import quick_action_bar

        # 从 result 中恢复 parsed_intent（如果 state 上还没有）
        if state.parsed_intent is None:
            raw = getattr(result, "parsed_intent", None)
            if isinstance(raw, dict):
                try:
                    state.parsed_intent = ParsedIntent(**raw)
                except Exception:  # noqa: BLE001
                    pass
            elif isinstance(raw, ParsedIntent):
                state.parsed_intent = raw

        async def _on_apply(action) -> None:
            """点击控件 → 用新 intent 直接重跑（run_with_intent 短路）."""
            if hasattr(state, "on_quick_action") and state.on_quick_action:
                await state.on_quick_action(action.intent, action.label)
            else:
                ui.notify(f"未连接到 orchestrator: {action.label}", type="warning")

        quick_action_bar(state, layer, _on_apply)

    # Tab 切换 + action buttons（Phase 4h M1）
    with ui.row().classes("w-full items-center gap-2 px-4 border-b").style(
        f"background: {COLORS['surface_2']};"
    ):
        with ui.tabs().classes("flex-none") as tabs:
            tab_table = ui.tab("📊 数据")
            tab_chart = ui.tab("📈 图表")
            tab_sql = ui.tab("📝 SQL")
        ui.space()
        from xs_abi.app.components.action_buttons import action_buttons
        action_buttons(state)

    with ui.tab_panels(tabs, value=tab_table).classes("w-full p-4 flex-1"):
        with ui.tab_panel(tab_table):
            result_table(result)
        with ui.tab_panel(tab_chart):
            result_chart(result)
        with ui.tab_panel(tab_sql):
            result_sql(result)

    # Phase 4h M4: 底部长尾"继续问"输入框
    _render_follow_up_input(state)
