"""结果区右上角 action buttons — ⭐收藏 / 📤导出 / 📋复制 SQL."""
from __future__ import annotations

import csv
import io
from typing import Any

from nicegui import ui

from xs_abi.app.services.favorite_store import add_favorite
from xs_abi.app.theme import COLORS


def action_buttons(state: Any) -> None:
    """渲染 ⭐ 📤 📋 📍 四个 action 按钮."""
    with ui.row().classes("items-center gap-1"):
        ui.button("⭐", on_click=lambda: _open_favorite_dialog(state)) \
            .props("flat dense").tooltip("收藏此查询")
        ui.button("📤", on_click=lambda: _export_csv(state)) \
            .props("flat dense").tooltip("导出 CSV")
        ui.button("📋", on_click=lambda: _copy_sql(state)) \
            .props("flat dense").tooltip("复制 SQL")
        # NEW: 数据标签 toggle
        ui.button("📍", on_click=lambda: _toggle_data_labels(state)) \
            .props("flat dense").tooltip("显示/隐藏数据点上的具体数字")


def _open_favorite_dialog(state: Any) -> None:
    """收藏 dialog（M2 已实现，保留）."""
    if not getattr(state, "result", None):
        ui.notify("没有结果可收藏", type="warning")
        return

    result = state.result
    default_label = (state.current_query or result.metric or "")[:30]

    with ui.dialog() as dialog, ui.card().classes("min-w-[400px]"):
        ui.label("⭐ 收藏这个查询").style("font-size:18px;font-weight:700")
        ui.label(state.current_query).style(f"color:{COLORS['text_dim']};font-size:13px;margin-top:4px")
        label_input = ui.input(
            label="给这个查询起个名字（默认用原句）",
            value=default_label,
        ).classes("w-full")

        with ui.row().classes("w-full justify-end gap-2 mt-4"):
            ui.button("取消", on_click=dialog.close).props("flat")

            def _save():
                pi = getattr(result, "parsed_intent", None) or getattr(state, "parsed_intent", None)
                pi_dict = pi.model_dump() if hasattr(pi, "model_dump") else (pi or {})
                metric_name = result.metric or (
                    pi_dict.get("metrics", [""])[0] if pi_dict else ""
                )
                fav = add_favorite(
                    label=label_input.value or default_label,
                    nl_query=state.current_query or "",
                    parsed_intent=pi_dict,
                    chart_type=result.chart_type or "",
                    metric_name=metric_name,
                )
                ui.notify(f"已收藏 ⭐ {fav.label}", type="positive")
                dialog.close()
                if hasattr(state, "refresh"):
                    state.refresh()

            ui.button("保存", on_click=_save).props("color=primary")

    dialog.open()


def _export_csv(state: Any) -> None:
    """把 result.columns + result.rows 导出为 CSV，触发浏览器下载."""
    if not getattr(state, "result", None):
        ui.notify("没有结果可导出", type="warning")
        return
    result = state.result
    if not result.columns or not result.rows:
        ui.notify("结果为空", type="warning")
        return

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(result.columns)
    for row in result.rows:
        writer.writerow(row)

    fname = f"xs_abi_{result.metric or 'result'}.csv"
    ui.download(buf.getvalue().encode("utf-8-sig"), fname)  # utf-8-sig 让 Excel 识别中文
    ui.notify(f"已导出 {fname}", type="positive")


def _copy_sql(state: Any) -> None:
    """复制 SQL 到剪贴板（用 NiceGUI ui.run_javascript）."""
    if not getattr(state, "result", None) or not state.result.sql:
        ui.notify("没有 SQL 可复制", type="warning")
        return
    sql = state.result.sql.replace("`", r"\`").replace("\\", "\\\\")  # JS 转义
    ui.run_javascript(
        f"navigator.clipboard.writeText(`{sql}`)"
    )
    ui.notify("✓ SQL 已复制到剪贴板", type="positive")


def _toggle_data_labels(state: Any) -> None:
    """切换 ECharts series.label.show（全局所有 chart 实例）."""
    state.show_data_labels = not getattr(state, "show_data_labels", False)
    label = "✓ 显示数据标签" if state.show_data_labels else "已隐藏数据标签"
    ui.notify(label, type="info")
    # 用 JS 修改全部 echart 实例
    show = "true" if state.show_data_labels else "false"
    js = f"""
    (function(){{
        document.querySelectorAll('.echarts').forEach(function(el) {{
            var inst = window.echarts && window.echarts.getInstanceByDom(el);
            if (inst) {{
                var opt = inst.getOption();
                if (opt.series) {{
                    opt.series.forEach(function(s) {{
                        if (s.label) s.label.show = {show};
                    }});
                    inst.setOption(opt);
                }}
            }}
        }});
    }})();
    """
    ui.run_javascript(js)
