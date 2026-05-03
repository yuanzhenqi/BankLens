"""结果表格 — 增强样式（斑马纹 / hover / 数值格式化 / 最值高亮 / sortable）."""
from __future__ import annotations

from typing import Any

from nicegui import ui


_RATE_KEYWORDS = ("rate", "ratio", "pct", "percent", "share", "utilization", "_distribution")
_AMOUNT_KEYWORDS = ("amount", "balance", "limit", "credit_limit", "principal")
_DATE_KEYWORDS = ("date", "month", "quarter", "year")


def _detect_col_type(col: str, sample_value: Any) -> str:
    """返回 'rate' / 'amount' / 'count' / 'date' / 'string'."""
    cl = col.lower()
    if any(k in cl for k in _DATE_KEYWORDS):
        return "date"
    if any(k in cl for k in _RATE_KEYWORDS):
        return "rate"
    if any(k in cl for k in _AMOUNT_KEYWORDS):
        return "amount"
    if isinstance(sample_value, (int, float)) and sample_value is not None:
        return "count"
    return "string"


def _value_formatter_js(col_type: str) -> str:
    """返回 valueFormatter JS 字符串（AG-Grid 接受）."""
    if col_type == "rate":
        return ":value => params.value == null ? '' : (params.value*100).toFixed(2) + '%'"
    if col_type == "amount":
        return (":value => params.value == null ? '' : "
                "(params.value >= 1e6 ? '¥' + (params.value/1e6).toFixed(2)+'M' : "
                "(params.value >= 1e3 ? '¥' + (params.value/1e3).toFixed(1)+'K' : "
                "'¥' + params.value.toLocaleString()))")
    if col_type == "count":
        return ":value => params.value == null ? '' : params.value.toLocaleString()"
    return ""  # date / string 不格式化


def _max_min_class_rules(col: str, rows: list, col_idx: int) -> dict:
    """对该列计算 max / min，返回 cellClassRules（高亮单元格）."""
    nums = [r[col_idx] for r in rows
            if col_idx < len(r) and isinstance(r[col_idx], (int, float)) and r[col_idx] is not None]
    if len(nums) < 2:
        return {}
    mx, mn = max(nums), min(nums)
    if mx == mn:
        return {}
    return {
        "ag-cell-max-value": f"params.value === {mx}",
        "ag-cell-min-value": f"params.value === {mn}",
    }


def result_table(result: Any) -> None:
    """渲染 result.columns / result.rows，自动识别列类型 + 应用样式."""
    if not result.rows:
        ui.label("（无数据）").style("color: #8a9a91; padding: 20px;")
        return

    cols = result.columns
    rows = result.rows
    sample_row = rows[0] if rows else [None] * len(cols)

    col_defs = []
    for i, c in enumerate(cols):
        sample = sample_row[i] if i < len(sample_row) else None
        col_type = _detect_col_type(c, sample)

        col_def: dict[str, Any] = {
            "field": c,
            "headerName": c,  # 后续可从 metric 元数据拿 label
            "sortable": True,
            "filter": True,
            "resizable": True,
            "flex": 1,
            "minWidth": 100,
        }
        if col_type in ("count", "rate", "amount"):
            col_def["type"] = "numericColumn"
            col_def["cellClass"] = "tabular-nums"
            fmt = _value_formatter_js(col_type)
            if fmt:
                col_def["valueFormatter"] = fmt
            # 最值高亮
            class_rules = _max_min_class_rules(c, rows, i)
            if class_rules:
                col_def["cellClassRules"] = class_rules

        col_defs.append(col_def)

    # 转成行 dict
    row_dicts = [
        {c: (r[i] if i < len(r) else None) for i, c in enumerate(cols)}
        for r in rows
    ]

    ui.aggrid({
        "columnDefs": col_defs,
        "rowData": row_dicts,
        "domLayout": "autoHeight",
        "rowClassRules": {
            "ag-row-zebra": "node.rowIndex % 2 === 1",
        },
    }).classes("w-full ag-theme-quartz-emerald")
