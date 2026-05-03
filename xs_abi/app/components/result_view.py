"""主区 Tab 容器：表格 / 图表 / SQL."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.components.result_chart import result_chart
from xs_abi.app.components.result_sql import result_sql
from xs_abi.app.components.result_table import result_table
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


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
        from xs_abi.app.components.vintage_view import vintage_view
        vintage_view(result)
        # vintage view 自带视图切换；在主区下方提供 SQL 折叠面板
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        return

    # Phase 4e: KPI bundle (多 metric) 走专用 grid 视图
    if getattr(result, "kpi_bundle", None) and len(result.kpi_bundle) > 1:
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
        return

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
