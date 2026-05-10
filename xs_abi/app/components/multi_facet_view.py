"""按某 dim 列拆 small multiples — Phase 4o S4.

输入：3 列结果 [col0, facet_dim, metric]，按 facet_dim 唯一值拆成 2×N grid，
每格一个 mini line chart + mini table。
"""
from __future__ import annotations

from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS


def multi_facet_view(result: Any, facet_dim_index: int = 1) -> None:
    """按 facet_dim 列拆 small multiples 渲染."""
    rows = result.rows
    columns = result.columns
    if facet_dim_index >= len(columns) or len(columns) < 3:
        ui.label("数据不支持拆分视图").style(
            f"color: {COLORS['warning']}; padding: 16px"
        )
        return

    facet_dim_name = columns[facet_dim_index]
    facet_values = sorted({r[facet_dim_index] for r in rows})
    n = len(facet_values)
    if n == 0:
        ui.label("（无数据）").style(f"color: {COLORS['text_dim']}; padding: 16px")
        return
    cols_per_row = 1 if n <= 1 else (2 if n <= 4 else 3)

    # 子表 columns（去掉 facet_dim）
    sub_cols = [c for i, c in enumerate(columns) if i != facet_dim_index]

    column_labels = getattr(result, "column_labels", None) or {}
    label_dim = column_labels.get(facet_dim_name, facet_dim_name)

    with ui.grid(columns=cols_per_row).classes("w-full gap-3 p-3"):
        for fv in facet_values:
            sub_rows = [
                [v for i, v in enumerate(r) if i != facet_dim_index]
                for r in rows if r[facet_dim_index] == fv
            ]
            _render_facet_card(label_dim, fv, sub_cols, sub_rows, column_labels)


def _render_facet_card(
    facet_dim_label: str, facet_value: Any,
    sub_cols: list[str], sub_rows: list[list],
    column_labels: dict,
) -> None:
    """单格子卡 — 标题 + mini chart + mini table."""
    from xs_abi.app.components.result_chart import (
        _line_option, _yaxis_formatter_js,
    )
    from xs_abi.app.components.result_table import _build_table_props

    with ui.card().classes("w-full").style(
        f"padding: 8px 10px; border-radius: 6px; "
        f"border: 1px solid {COLORS['border']};"
    ):
        # 标题
        ui.label(f"{facet_dim_label} = {facet_value}").style(
            f"font-size: 13px; font-weight: 600; color: {COLORS['text']}; "
            f"margin-bottom: 6px;"
        )

        # mini chart — 仅当 sub_cols 有 2 列（time + metric）才画 line
        if len(sub_cols) == 2 and sub_rows:
            opt = _line_option(sub_cols, sub_rows)
            # 紧凑模式：缩字号 + 调 grid padding
            opt.setdefault("grid", {}).update({
                "top": 12, "bottom": 28, "left": 44, "right": 12,
            })
            if "xAxis" in opt:
                opt["xAxis"].setdefault("axisLabel", {})["fontSize"] = 9
            if "yAxis" in opt:
                opt["yAxis"].setdefault("axisLabel", {})["fontSize"] = 9
            ui.echart(opt).classes("w-full").style("height: 140px")

        # mini table — 紧凑 dense
        if sub_rows:
            q_cols, q_rows = _build_table_props(
                sub_cols, sub_rows, column_labels,
            )
            tbl_height = min(40 + len(q_rows) * 28, 200)
            ui.table(
                columns=q_cols, rows=q_rows, row_key=sub_cols[0],
                pagination={"rowsPerPage": 0},
            ).classes("w-full").style(
                f"max-height: {tbl_height}px; font-size: 11px;"
            ).props("dense flat")
