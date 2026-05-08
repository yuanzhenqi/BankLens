"""ECharts 图表 + Viz Picker 规则.

Phase 4c 支持 7 种图：kpi / bignumber / line / bar / bar_stacked / pie / funnel
+ table 兜底降级。ECharts option 是 dict，NiceGUI 的 ui.echart 直接接受。
"""
from __future__ import annotations

from typing import Any

from xs_abi.app.theme import COLORS


_RATE_KEYS = ("rate", "ratio", "pct", "share", "utilization", "_distribution")
_AMOUNT_KEYS = ("amount", "balance", "limit")


def _format_expr(var: str, col: str) -> str:
    """共用格式化表达式（rate/amount/count），var 是 JS 变量名."""
    cl = (col or "").lower()
    if any(k in cl for k in _RATE_KEYS):
        return f"({var} * 100).toFixed(2) + '%'"
    if any(k in cl for k in _AMOUNT_KEYS):
        return (
            f"{var} >= 1e6 ? '¥' + ({var}/1e6).toFixed(1) + 'M' : "
            f"({var} >= 1e3 ? '¥' + ({var}/1e3).toFixed(1) + 'K' : '¥' + {var})"
        )
    return f"{var}.toLocaleString()"


def _yaxis_formatter_js(value_col_name: str) -> str:
    """ECharts axisLabel.formatter — 签名 (value) => string.

    rate → 'X.XX%' / amount → '¥1.5M' / count → 千分位.
    NiceGUI 约定: 须放在 ':formatter' key 上，value 是纯 JS。
    """
    return f"value => value == null ? '' : {_format_expr('value', value_col_name)}"


def _label_formatter_js(value_col_name: str) -> str:
    """ECharts series.label.formatter — 签名 (params) => string.

    与 axisLabel 不同：label 的回调收到 params 对象，要 params.value。
    """
    return (
        f"params => params.value == null ? '' : "
        f"{_format_expr('params.value', value_col_name)}"
    )


def build_echart_option(
    columns: list[str], rows: list[list], chart_type: str,
) -> dict[str, Any]:
    """构造 ECharts option dict. 见前端 spec §5.2 Viz Picker 规则."""
    if chart_type == "table":
        return {"_skip": True}
    if chart_type == "kpi":
        return _kpi_option(columns, rows)
    if chart_type == "bignumber":
        return _bignumber_option(columns, rows)
    if chart_type == "line":
        return _line_option(columns, rows)
    if chart_type == "bar":
        return _bar_option(columns, rows, stacked=False)
    if chart_type == "bar_stacked":
        return _bar_option(columns, rows, stacked=True)
    if chart_type == "pie":
        return _pie_option(columns, rows)
    if chart_type == "funnel":
        return _funnel_option(columns, rows)
    if chart_type == "heatmap":
        return _heatmap_option(columns, rows)
    return {"_skip": True}


def _kpi_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """KPI 单值（fontSize=48）."""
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


def _bignumber_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """大字号 KPI（PoC 阶段不做同/环比，仅大字号 fontSize=64）."""
    if not rows or len(rows[0]) < 1:
        return {"_skip": True}
    value = rows[0][0]
    text = _format_value(value)
    return {
        "graphic": [{
            "type": "text",
            "left": "center",
            "top": "middle",
            "style": {
                "text": text,
                "fontSize": 64,
                "fontWeight": "bold",
                "fill": COLORS["primary"],
            },
        }],
    }


def _line_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """折线图."""
    x_data = [str(row[0]) for row in rows]
    y_data = [row[1] if len(row) > 1 else None for row in rows]
    value_col = columns[1] if len(columns) >= 2 else "value"
    axis_fmt = _yaxis_formatter_js(value_col)
    label_fmt = _label_formatter_js(value_col)
    return {
        "xAxis": {"type": "category", "data": x_data},
        "yAxis": {"type": "value", "axisLabel": {":formatter": axis_fmt}},
        "series": [{
            "type": "line",
            "data": y_data,
            "smooth": False,
            "lineStyle": {"color": COLORS["primary"]},
            "itemStyle": {"color": COLORS["primary"]},
            "label": {"show": False, "position": "top", "fontSize": 10,
                      ":formatter": label_fmt},
        }],
        "tooltip": {"trigger": "axis"},
        "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
    }


def _bar_option(
    columns: list[str], rows: list[list], stacked: bool = False,
) -> dict[str, Any]:
    """柱状图：默认普通柱；stacked=True 且三列时为堆叠柱（[dim1, dim2, value]）."""
    if not rows:
        return {"_skip": True}
    if not stacked or len(columns) < 3:
        x_data = [str(row[0]) for row in rows]
        y_data = [row[1] if len(row) > 1 else None for row in rows]
        value_col = columns[1] if len(columns) >= 2 else "value"
        axis_fmt = _yaxis_formatter_js(value_col)
        label_fmt = _label_formatter_js(value_col)
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value", "axisLabel": {":formatter": axis_fmt}},
            "series": [{
                "type": "bar",
                "data": y_data,
                "itemStyle": {"color": COLORS["primary"]},
                "label": {"show": False, "position": "top", "fontSize": 10,
                          ":formatter": label_fmt},
            }],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }
    value_col = columns[2] if len(columns) >= 3 else "value"
    axis_fmt = _yaxis_formatter_js(value_col)
    label_fmt = _label_formatter_js(value_col)
    dim1_vals = sorted({r[0] for r in rows})
    dim2_vals = sorted({r[1] for r in rows})
    series = []
    for d2 in dim2_vals:
        s_data = []
        for d1 in dim1_vals:
            v = next((r[2] for r in rows if r[0] == d1 and r[1] == d2), 0)
            s_data.append(v)
        series.append({
            "name": str(d2),
            "type": "bar",
            "stack": "total",
            "data": s_data,
            "label": {"show": False, "position": "inside", "fontSize": 9,
                      ":formatter": label_fmt},
        })
    return {
        "xAxis": {"type": "category", "data": [str(d) for d in dim1_vals]},
        "yAxis": {"type": "value", "axisLabel": {":formatter": axis_fmt}},
        "series": series,
        "legend": {"data": [str(d) for d in dim2_vals]},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"top": 40, "bottom": 40, "left": 50, "right": 20},
    }


def _pie_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """环形饼图 — 单维分类构成；中心显示总数."""
    if not rows or len(columns) < 2:
        return {"_skip": True}
    data = [{"name": str(r[0]), "value": r[1]} for r in rows]
    total = sum(r[1] for r in rows if r[1] is not None)
    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {"orient": "vertical", "right": 10, "top": "middle"},
        "series": [{
            "type": "pie",
            "radius": ["40%", "70%"],
            "center": ["40%", "50%"],
            "label": {"formatter": "{b}\n{d}%"},
            "data": data,
        }],
        "graphic": [{
            "type": "text",
            "left": "40%",
            "top": "middle",
            "style": {
                "text": _format_value(total),
                "textAlign": "center",
                "fontSize": 18,
                "fontWeight": "bold",
                "fill": COLORS["primary"],
            },
        }],
    }


def _funnel_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """漏斗图 — stage 流失；按值降序自动排序."""
    if not rows or len(columns) < 2:
        return {"_skip": True}
    sorted_rows = sorted(rows, key=lambda r: r[1] or 0, reverse=True)
    data = [{"name": str(r[0]), "value": r[1]} for r in sorted_rows]
    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c}"},
        "series": [{
            "type": "funnel",
            "left": "10%",
            "top": 20,
            "bottom": 20,
            "width": "80%",
            "min": 0,
            "sort": "descending",
            "gap": 2,
            "label": {"show": True, "position": "inside"},
            "labelLine": {
                "length": 10,
                "lineStyle": {"width": 1, "type": "solid"},
            },
            "data": data,
        }],
    }


def _format_amount_compact(amt: float | None) -> str:
    """放款金额紧凑格式：1.5M / 12.3K / 500."""
    if amt is None:
        return ""
    if amt >= 1_000_000:
        return f"¥{amt/1_000_000:.1f}M"
    if amt >= 1000:
        return f"¥{amt/1000:.1f}K"
    return f"¥{amt:.0f}"


def _heatmap_option(
    columns: list[str],
    rows: list[list],
    selected_segment: str = "all",
    cohort_amounts: dict | None = None,
    compact: bool = False,
) -> dict:
    """Vintage heatmap — cohort × MOB → dpd_rate 颜色梯度.

    输入 6 列 [cohort, mob, segment, dpd_rate, cohort_amount, cohort_count].
    仅渲染 segment = selected_segment 的行（默认 'all'）.
    Y 轴 cohort 倒序（最新在顶）；若传 cohort_amounts，Y 轴 label 含放款金额.
    compact=True 用于 small multiples 场景，调小字号 + Y 轴换行.
    """
    if not rows:
        return {"_skip": True}
    filtered = [r for r in rows if str(r[2]) == selected_segment]
    if not filtered:
        return {"_skip": True}
    cohorts = sorted({str(r[0]) for r in filtered}, reverse=True)
    mobs = sorted({int(r[1]) for r in filtered})
    cohort_to_idx = {c: i for i, c in enumerate(cohorts)}
    mob_to_idx = {m: i for i, m in enumerate(mobs)}
    # Y 轴 label：cohort 日期 + 放款金额（如有）
    if cohort_amounts:
        if compact:
            yaxis_labels = [
                f"{c}\n{_format_amount_compact(cohort_amounts.get(c))}"
                if cohort_amounts.get(c) is not None else c
                for c in cohorts
            ]
        else:
            yaxis_labels = [
                f"{c}  {_format_amount_compact(cohort_amounts.get(c))}"
                if cohort_amounts.get(c) is not None else c
                for c in cohorts
            ]
    else:
        yaxis_labels = cohorts
    # 数据点用 dict 形式，name 字段携带格式化后的百分比，label formatter 用 {b} 显示
    data = []
    for r in filtered:
        rate = r[3]
        if rate is None:
            continue
        data.append({
            "value": [mob_to_idx[int(r[1])], cohort_to_idx[str(r[0])], rate],
            "name": f"{rate*100:.2f}%",
        })

    # grid + label fontSize 按 compact 调
    grid_cfg = (
        {"top": 30, "bottom": 60, "left": 70, "right": 20}
        if compact
        else {"top": 50, "bottom": 80, "left": 100, "right": 30}
    )
    cell_label_fontsize = 7 if compact else 9
    yaxis_label_fontsize = 9 if compact else 11

    return {
        "tooltip": {
            "position": "top",
            "formatter": (
                "MOB {@[0]} / Cohort {@[1]}<br/>"
                "DPD rate: {b}"
            ),
        },
        "grid": grid_cfg,
        "xAxis": {
            "type": "category",
            "data": [str(m) for m in mobs],
            "name": "MOB",
            "splitArea": {"show": True},
            "axisLabel": {"fontSize": 9 if compact else 11},
        },
        "yAxis": {
            "type": "category",
            "data": yaxis_labels,
            "name": "" if compact else "Cohort (放款金额)",
            "splitArea": {"show": True},
            "axisLabel": {
                "fontSize": yaxis_label_fontsize,
                "lineHeight": 12 if compact else 14,
            },
        },
        "visualMap": {
            "min": 0, "max": 0.10,
            "calculable": True,
            "orient": "horizontal",
            "left": "center",
            "bottom": 10,
            "inRange": {"color": ["#ffffff", "#fffacd", "#dc2626"]},
        },
        "series": [{
            "type": "heatmap",
            "data": data,
            "label": {
                "show": True,
                "formatter": "{b}",
                "fontSize": cell_label_fontsize,
            },
            "emphasis": {
                "itemStyle": {"shadowBlur": 8, "shadowColor": "rgba(0,0,0,0.3)"},
            },
        }],
    }


def _table_option(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """表格兜底 — 不画图，由调用方降级渲染表格."""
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
    # Phase 4k T2: 加中文 metric_label 作为 chart 顶部标题
    metric_label = getattr(result, "metric_label", None)
    if metric_label:
        option["title"] = {
            "text": metric_label,
            "left": "center",
            "top": 5,
            "textStyle": {"fontSize": 14, "fontWeight": 600, "color": "#15302a"},
        }
        # 给 grid 顶部腾空间
        if "grid" in option:
            option["grid"]["top"] = max(option["grid"].get("top", 20), 40)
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
