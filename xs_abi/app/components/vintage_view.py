"""Vintage 专用视图：切片器（segment 选择）+ heatmap/table 视图 toggle + small multiples toggle.

只在 chart_type='heatmap' 时启用（result_view 路由）.
"""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.components.result_chart import _heatmap_option
from xs_abi.app.theme import COLORS


def _format_amount(amt: float) -> str:
    """放款金额格式化：> 1M 显示百万，否则千位."""
    if amt is None:
        return "—"
    if amt >= 1_000_000:
        return f"¥{amt/1_000_000:.1f}M"
    if amt >= 1000:
        return f"¥{amt/1000:.1f}K"
    return f"¥{amt:.0f}"


def vintage_view(result: Any) -> None:
    """渲染 vintage 视图.

    result 应为含 columns/rows 的对象，columns 为 6 列 vintage 输出
    [cohort, mob, segment, dpd_rate, cohort_amount, cohort_count].
    """
    if not result.rows:
        ui.label("无 vintage 数据").style(f"color: {COLORS['text_dim']};")
        return

    columns = result.columns
    rows = result.rows

    # 提取所有 segment 值
    segments = sorted({str(r[2]) for r in rows})
    has_multi_segment = len(segments) > 1 and segments != ["all"]

    # 状态
    state = {
        "selected_segment": segments[0],   # 默认第一个（通常 'all'）
        "view_mode": "heatmap",            # 'heatmap' | 'table'
        "show_multiples": False,
    }

    main_area = ui.column().classes("w-full")

    def _refresh():
        main_area.clear()
        with main_area:
            if state["show_multiples"] and has_multi_segment:
                _render_multiples(columns, rows, segments, state["view_mode"])
            else:
                _render_single(columns, rows, state["selected_segment"], state["view_mode"])

    # 顶部控制条
    with ui.row().classes("w-full items-center gap-4 p-2").style(
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        if has_multi_segment:
            ui.label("客群:").style(f"color: {COLORS['text_dim']};")
            def _on_seg(e):
                state["selected_segment"] = e.value
                _refresh()
            ui.select(
                options=segments,
                value=state["selected_segment"],
                on_change=_on_seg,
            ).style("min-width: 120px;")

        ui.label("视图:").style(f"color: {COLORS['text_dim']};")
        def _on_view(e):
            state["view_mode"] = e.value
            _refresh()
        ui.toggle(
            options=["heatmap", "table"],
            value=state["view_mode"],
            on_change=_on_view,
        )

        if has_multi_segment:
            def _on_mult(e):
                state["show_multiples"] = e.value
                _refresh()
            ui.switch(
                "Small multiples",
                value=state["show_multiples"],
                on_change=_on_mult,
            )

    _refresh()


def _render_single(columns, rows, selected_segment, view_mode):
    """单 segment 视图（含放款金额参考列）."""
    if view_mode == "heatmap":
        with ui.row().classes("w-full"):
            with ui.column().classes("w-32 p-2 gap-1"):
                ui.label("放款金额").style(
                    f"font-size: 11px; color: {COLORS['text_dim']};"
                )
                seg_rows = [r for r in rows if str(r[2]) == selected_segment]
                cohort_to_amount = {
                    str(r[0]): r[4] for r in seg_rows if r[4] is not None
                }
                cohorts_sorted = sorted(cohort_to_amount, reverse=True)
                for c in cohorts_sorted:
                    ui.label(_format_amount(cohort_to_amount[c])).style(
                        "font-size: 12px;"
                    )
            with ui.column().classes("flex-1"):
                opt = _heatmap_option(columns, rows, selected_segment=selected_segment)
                ui.echart(opt).classes("w-full").style("height: 400px;")
    else:  # table
        seg_rows = [r for r in rows if str(r[2]) == selected_segment]
        col_defs = [
            {"field": "cohort", "headerName": "Cohort"},
            {"field": "mob", "headerName": "MOB"},
            {
                "field": "dpd_rate", "headerName": "DPD Rate",
                "valueFormatter": ":value => (params.value*100).toFixed(2)+'%'",
            },
            {"field": "cohort_amount", "headerName": "放款金额"},
            {"field": "cohort_count", "headerName": "放款数"},
        ]
        row_dicts = [
            {
                "cohort": str(r[0]), "mob": int(r[1]), "dpd_rate": r[3],
                "cohort_amount": r[4], "cohort_count": r[5],
            }
            for r in seg_rows
        ]
        ui.aggrid({
            "columnDefs": col_defs,
            "rowData": row_dicts,
        }).classes("w-full").style("height: 400px;")


def _render_multiples(columns, rows, segments, view_mode):
    """Small multiples：每个 segment 一个小 panel."""
    real_segments = [s for s in segments if s != "all"]
    n = len(real_segments)
    cols_per_row = 2 if n <= 4 else 3
    rows_count = (n + cols_per_row - 1) // cols_per_row

    with ui.column().classes("w-full"):
        for i in range(rows_count):
            with ui.row().classes("w-full"):
                for j in range(cols_per_row):
                    idx = i * cols_per_row + j
                    if idx >= n:
                        break
                    seg = real_segments[idx]
                    with ui.column().classes("flex-1 p-2 gap-1"):
                        ui.label(f"客群: {seg}").style(
                            f"font-weight: bold; color: {COLORS['text']};"
                        )
                        if view_mode == "heatmap":
                            opt = _heatmap_option(columns, rows, selected_segment=seg)
                            ui.echart(opt).classes("w-full").style("height: 280px;")
                        else:
                            seg_rows = [r for r in rows if str(r[2]) == seg]
                            ui.label(f"{len(seg_rows)} 行（table 视图）").style(
                                f"color: {COLORS['text_dim']};"
                            )
