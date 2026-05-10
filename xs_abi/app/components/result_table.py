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


def is_pivotable(columns: list[str], rows: list[list]) -> bool:
    """Phase 4o S3: 判断 [time/string, dim, metric] 3 列数据是否适合 pivot.

    条件：
    - 列数 = 3
    - col[2] 是数值（metric）
    - col[1] 唯一值 ∈ [2, 12]（避免列爆炸）
    - rows ≥ 6（太少不值得 pivot）
    """
    if len(columns) != 3 or len(rows) < 6:
        return False
    sample = rows[0][2] if len(rows[0]) >= 3 else None
    if sample is not None and not isinstance(sample, (int, float)):
        return False
    col1_uniques = {r[1] for r in rows if len(r) > 1}
    return 2 <= len(col1_uniques) <= 12


def pivot_3col(
    columns: list[str], rows: list[list],
) -> tuple[list[str], list[list]]:
    """Phase 4o S3: [time, dim, metric] → time 行 × dim 列 矩阵.

    返回 (pivoted_columns, pivoted_rows)。Sparse cell 填 None。
    """
    time_col, dim_col, _metric_col = columns
    times = sorted({r[0] for r in rows})
    dims = sorted({r[1] for r in rows})
    pivoted_cols = [time_col] + [str(d) for d in dims]
    pivoted_rows: list[list] = []
    lookup: dict[tuple, Any] = {(r[0], r[1]): r[2] for r in rows}
    for t in times:
        pivoted_rows.append([t] + [lookup.get((t, d)) for d in dims])
    return pivoted_cols, pivoted_rows


def _build_table_props(
    columns: list[str], rows: list[list],
    column_labels: dict | None,
    metric_col_type: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """共用：把 columns/rows 转成 q-table 需要的 columns/rows dict 列表."""
    column_labels = column_labels or {}
    sample_row = rows[0] if rows else []
    col_types: list[str] = []
    q_cols: list[dict] = []
    for i, c in enumerate(columns):
        sample = sample_row[i] if i < len(sample_row) else None
        ct = _detect_col_type(c, sample)
        # pivot 后第 0 列是 time，其余列是 dim 值（实际值是 metric 数值）—
        # 用 metric_col_type 作为 hint 让所有 metric 列共用同一格式器
        if metric_col_type and i > 0:
            ct = metric_col_type
        col_types.append(ct)
        q_cols.append({
            "name": c,
            "label": column_labels.get(c, c),
            "field": c,
            "sortable": True,
            "align": "right" if ct in ("rate", "amount", "count") else "left",
        })
    q_rows: list[dict] = []
    for r in rows:
        d = {}
        for i, c in enumerate(columns):
            raw = r[i] if i < len(r) else None
            d[c] = _format_cell_value(raw, col_types[i])
        q_rows.append(d)
    return q_cols, q_rows


def result_table(result: Any) -> None:
    """渲染 result.columns / result.rows.

    Phase 4o S3: 3 列数据自动 pivot 成二维矩阵（行=time，列=dim 值）。
    """
    if not result.rows:
        ui.label("（无数据）").style("color: #8a9a91; padding: 20px;")
        return

    column_labels = getattr(result, "column_labels", None)
    columns = result.columns
    rows = result.rows

    # Phase 4o S3: 试 pivot
    if is_pivotable(columns, rows):
        # metric 列类型（rate/amount/count）— pivot 后所有数值列共用此格式
        metric_col_type = _detect_col_type(columns[2], rows[0][2])
        pivoted_cols, pivoted_rows = pivot_3col(columns, rows)
        # 给 dim 值列名加上 column_labels（保留原 metric label 作 hint）
        q_cols, q_rows = _build_table_props(
            pivoted_cols, pivoted_rows, column_labels,
            metric_col_type=metric_col_type,
        )
        n = len(q_rows)
        height_px = min(56 + n * 32 + 32, 520)
        ui.table(
            columns=q_cols, rows=q_rows, row_key=pivoted_cols[0],
            pagination={"rowsPerPage": 0},
        ).classes("w-full").style(
            f"max-height: {height_px}px"
        ).props("dense flat")
        ui.label(
            f"提示：已按 {columns[1]} 透视为 {len(pivoted_rows)}×{len(pivoted_cols)-1} 矩阵"
        ).style("color: #8a9a91; font-size: 11px; margin-top: 4px")
        return

    # 默认平铺
    q_cols, q_rows = _build_table_props(columns, rows, column_labels)
    n = len(q_rows)
    height_px = min(56 + n * 32 + 32, 520)
    ui.table(
        columns=q_cols, rows=q_rows, row_key=columns[0],
        pagination={"rowsPerPage": 0},
    ).classes("w-full").style(
        f"max-height: {height_px}px"
    ).props("dense flat")
