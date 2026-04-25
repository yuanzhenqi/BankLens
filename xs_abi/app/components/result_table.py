"""AG-Grid 数据表（NiceGUI ui.aggrid 包装）."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.api import QueryResult
from xs_abi.app.theme import COLORS, density


def result_table(result: QueryResult) -> None:
    """渲染数据表. 数字列右对齐 + tabular-nums."""
    if not result.rows:
        ui.label("（空结果）").style(f"color: {COLORS['text_dim']};")
        return

    column_defs = []
    for i, col in enumerate(result.columns):
        is_numeric = result.rows and isinstance(result.rows[0][i], (int, float))
        col_def = {
            "headerName": col,
            "field": col,
            "sortable": True,
            "resizable": True,
        }
        if is_numeric:
            col_def["type"] = "numericColumn"
            col_def["cellStyle"] = {"font-variant-numeric": "tabular-nums",
                                    "text-align": "right"}
            col_def["valueFormatter"] = "params.value == null ? '' : params.value.toFixed(4)"
        column_defs.append(col_def)

    row_data = [
        {col: row[i] for i, col in enumerate(result.columns)}
        for row in result.rows
    ]

    ui.aggrid({
        "columnDefs": column_defs,
        "rowData": row_data,
        "rowHeight": density["row_height"],
        "headerHeight": density["row_height"] + 4,
        "domLayout": "autoHeight",
    }).classes("w-full").style("font-size: 12px;")
