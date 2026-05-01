"""KPI bundle 多 metric grid 渲染（2x2 / 3xN 自适应）."""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS


def _format_value(v: Any) -> str:
    """格式化 KPI 值：数字千分位/万亿单位，比率百分号，None 显示 '—'."""
    if v is None:
        return "—"
    try:
        f = float(v)
    except (ValueError, TypeError):
        return str(v)
    # 比率/百分比：绝对值小于 1 且非整数
    if abs(f) < 1 and f != int(f):
        return f"{f*100:.2f}%"
    if abs(f) >= 1_000_000_000:
        return f"{f/1_000_000_000:.2f}B"
    if abs(f) >= 1_000_000:
        return f"{f/1_000_000:.2f}M"
    if abs(f) >= 1000:
        return f"{f:,.0f}"
    # 整数原样；小数去尾零
    if f == int(f):
        return str(int(f))
    return f"{f:.2f}".rstrip("0").rstrip(".") or "0"


def kpi_bundle_view(result: Any) -> None:
    """multi-metric KPI grid 渲染。

    result 应有 kpi_bundle 字段（list of dict {metric, columns, rows, sql, error?}）.
    """
    bundle = getattr(result, "kpi_bundle", None) or []
    if not bundle:
        return
    n = len(bundle)
    cols = 2 if n <= 4 else 3

    with ui.grid(columns=cols).classes("w-full gap-4 p-4"):
        for entry in bundle:
            with ui.card().classes("p-4"):
                metric_name = entry.get("metric", "?")
                ui.label(metric_name).style(
                    f"font-size: 11px; color: {COLORS['text_dim']};"
                )
                if "error" in entry:
                    ui.label(f"⚠ {entry['error']}").style(
                        f"font-size: 12px; color: {COLORS['warning']};"
                    )
                else:
                    rows = entry.get("rows", [])
                    if rows and len(rows[0]) >= 1:
                        ui.label(_format_value(rows[0][0])).style(
                            f"font-size: 32px; font-weight: bold; color: {COLORS['primary']};"
                        )
                    else:
                        ui.label("—").style(
                            f"font-size: 32px; color: {COLORS['text_dim']};"
                        )
