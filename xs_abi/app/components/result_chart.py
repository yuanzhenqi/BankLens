"""ECharts 图表 + Viz Picker 规则.

Phase 2 支持 4 种图：kpi / line / bar / table（兜底降级）.
ECharts option 是 dict，NiceGUI 的 ui.echart 直接接受.
"""
from __future__ import annotations

from typing import Any

from xs_abi.app.theme import COLORS


def build_echart_option(
    columns: list[str], rows: list[list], chart_type: str,
) -> dict[str, Any]:
    """构造 ECharts option dict. 见前端 spec §5.2 Viz Picker 规则."""
    if chart_type == "table":
        return {"_skip": True}

    if chart_type == "kpi":
        if rows and len(rows[0]) >= 1:
            value = rows[0][0]
            text = _format_value(value)
        else:
            text = "—"
        return {
            "graphic": [{
                "type": "text",
                "left": "center",
                "top": "middle",
                "style": {
                    "text": text,
                    "fontSize": 48,
                    "fontWeight": "bold",
                    "fill": COLORS["primary"],
                },
            }],
        }

    if chart_type == "line":
        x_data = [str(row[0]) for row in rows]
        y_data = [row[1] if len(row) > 1 else None for row in rows]
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "line",
                "data": y_data,
                "smooth": False,
                "lineStyle": {"color": COLORS["primary"]},
                "itemStyle": {"color": COLORS["primary"]},
            }],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }

    if chart_type == "bar":
        x_data = [str(row[0]) for row in rows]
        y_data = [row[1] if len(row) > 1 else None for row in rows]
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "bar",
                "data": y_data,
                "itemStyle": {"color": COLORS["primary"]},
            }],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }

    return {"_skip": True}


def result_chart(result: Any) -> None:
    """根据 result.chart_type 渲染."""
    from nicegui import ui  # local import to avoid import side-effects in tests

    option = build_echart_option(result.columns, result.rows, result.chart_type)
    if option.get("_skip"):
        ui.label("（数据不适合图表展示，请看上方表格）").style(
            f"color: {COLORS['text_dim']};"
        )
        return
    ui.echart(option).classes("w-full").style("height: 240px;")


def _format_value(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        if 0 < v < 1:
            return f"{v * 100:.2f}%"
        return f"{v:,.2f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)
