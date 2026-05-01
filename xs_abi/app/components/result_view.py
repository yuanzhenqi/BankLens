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
        # 仍提供 SQL 折叠面板（显示主结果 SQL）
        with ui.expansion("查看 SQL", icon="code").classes("w-full"):
            from xs_abi.app.components.result_sql import result_sql
            result_sql(result)
        return

    # Tab 切换
    with ui.tabs().classes("w-full") as tabs:
        tab_table = ui.tab("📊 数据表格")
        tab_chart = ui.tab("📈 图表")
        tab_sql = ui.tab("📝 SQL")

    with ui.tab_panels(tabs, value=tab_table).classes("w-full p-4 flex-1"):
        with ui.tab_panel(tab_table):
            result_table(result)
        with ui.tab_panel(tab_chart):
            result_chart(result)
        with ui.tab_panel(tab_sql):
            result_sql(result)
