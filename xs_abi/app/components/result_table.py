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
    """返回 AG-Grid valueFormatter JS 字符串.

    AG-Grid valueFormatter 签名 (params) => string，须用 params.value。
    NiceGUI 约定: 须放在 ':valueFormatter' key 上，value 是纯 JS。
    """
    if col_type == "rate":
        return "params => params.value == null ? '' : (params.value*100).toFixed(2) + '%'"
    if col_type == "amount":
        return (
            "params => params.value == null ? '' : "
            "(params.value >= 1e6 ? '¥' + (params.value/1e6).toFixed(2)+'M' : "
            "(params.value >= 1e3 ? '¥' + (params.value/1e3).toFixed(1)+'K' : "
            "'¥' + params.value.toLocaleString()))"
        )
    if col_type == "count":
        return "params => params.value == null ? '' : params.value.toLocaleString()"
    return ""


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


def build_aggrid_config(
    columns: list[str],
    rows: list[list],
    column_labels: "dict[str, str] | None" = None,
) -> dict:
    """构造完整 ui.aggrid 配置（columnDefs + rowData + class rules）.

    可被 result_table() 与其他组件（如 KPI bundle 明细展开）共用。
    返回的 dict 直接传给 ui.aggrid(...) 即可。

    column_labels: 可选的 {col_name: 中文 label} 映射，用于 headerName。
    未传或 None 时退化为原 column name（向后兼容）。
    """
    if not rows:
        return {"columnDefs": [], "rowData": [], "domLayout": "autoHeight"}

    sample_row = rows[0]
    col_defs = []
    _labels = column_labels or {}
    for i, c in enumerate(columns):
        sample = sample_row[i] if i < len(sample_row) else None
        col_type = _detect_col_type(c, sample)

        col_def: dict[str, Any] = {
            "field": c,
            "headerName": _labels.get(c, c),  # 优先用中文 label，无则原名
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
                col_def[":valueFormatter"] = fmt
            cr = _max_min_class_rules(c, rows, i)
            if cr:
                col_def["cellClassRules"] = cr

        col_defs.append(col_def)

    row_dicts = [
        {c: (r[i] if i < len(r) else None) for i, c in enumerate(columns)}
        for r in rows
    ]
    return {
        "columnDefs": col_defs,
        "rowData": row_dicts,
        # Phase 4n S5: nicegui 3.x + AG-Grid v34 下 autoHeight 在 flex 父容器里
        # 算成 0 高度不显示。改 normal layout，调用方用 style 给显式高度。
        "domLayout": "normal",
        "rowClassRules": {"ag-row-zebra": "node.rowIndex % 2 === 1"},
    }


def _format_cell_value(value: Any, col_type: str) -> Any:
    """Server-side 格式化 — 不依赖前端 JS（避开 AG-Grid v34 + ui.table 的 JS callback 复杂性）."""
    if value is None:
        return ""
    if col_type == "rate" and isinstance(value, (int, float)):
        return f"{value * 100:.2f}%"
    if col_type == "amount" and isinstance(value, (int, float)):
        if value >= 1_000_000:
            return f"¥{value/1_000_000:.2f}M"
        if value >= 1_000:
            return f"¥{value/1_000:.1f}K"
        return f"¥{value:,.0f}"
    if col_type == "count" and isinstance(value, (int, float)):
        return f"{value:,.0f}"
    return value


def result_table(result: Any) -> None:
    """渲染 result.columns / result.rows — Phase 4n S5 二次修复.

    用 Quasar q-table（ui.table）替代 AG-Grid v34（NiceGUI 3.11 下 row 不渲染问题）.
    格式化在 server side 做，前端只显示纯字符串，避开所有 JS callback 兼容性。
    """
    if not result.rows:
        ui.label("（无数据）").style("color: #8a9a91; padding: 20px;")
        return

    column_labels = getattr(result, "column_labels", None) or {}
    sample_row = result.rows[0]
    col_types: list[str] = []
    columns: list[dict] = []
    for i, c in enumerate(result.columns):
        sample = sample_row[i] if i < len(sample_row) else None
        ct = _detect_col_type(c, sample)
        col_types.append(ct)
        columns.append({
            "name": c,
            "label": column_labels.get(c, c),
            "field": c,
            "sortable": True,
            "align": "right" if ct in ("rate", "amount", "count") else "left",
        })

    rows: list[dict] = []
    for r in result.rows:
        d = {}
        for i, c in enumerate(result.columns):
            raw = r[i] if i < len(r) else None
            d[c] = _format_cell_value(raw, col_types[i])
        rows.append(d)

    n = len(rows)
    height_px = min(56 + n * 32 + 32, 520)
    ui.table(
        columns=columns, rows=rows, row_key=result.columns[0],
        pagination={"rowsPerPage": 0},
    ).classes("w-full").style(
        f"max-height: {height_px}px"
    ).props("dense flat")
