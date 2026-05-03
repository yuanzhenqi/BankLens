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


def group_bundle_by_first_col(bundle: list[dict]) -> dict[str, list[dict]]:
    """按 entry 第一列列名分桶（time_col 同名的 metric 可合并到一张表）.

    返回 {first_col_name: [entry, ...]}；error entry 与 0 行 entry 跳过.
    """
    groups: dict[str, list[dict]] = {}
    for e in bundle:
        if "error" in e or not e.get("rows") or not e.get("columns"):
            continue
        if len(e.get("rows", [])) <= 1:
            # 单行无需合并；放到 'single_row' 桶
            groups.setdefault("__single_row__", []).append(e)
            continue
        first_col = e["columns"][0]
        groups.setdefault(first_col, []).append(e)
    return groups


def merge_group_rows(entries: list[dict]) -> tuple[list[str], list[dict]]:
    """合并同 first_col 的 entries 为单表 [first_col, metric1, metric2, ...].

    每 entry 取最右列作为 metric value.
    返回 (col_names, row_dicts).
    """
    if not entries:
        return [], []
    first_col = entries[0]["columns"][0]
    metric_names = [e["metric"] for e in entries]

    merged: dict = {}  # first_col_value → {metric_name: value}
    for entry in entries:
        for r in entry["rows"]:
            key = r[0]
            value = r[-1]  # 最右列是数值
            merged.setdefault(key, {})[entry["metric"]] = value

    col_names = [first_col] + metric_names
    sorted_keys = sorted(merged.keys())
    row_dicts = [
        {first_col: k, **{m: merged[k].get(m) for m in metric_names}}
        for k in sorted_keys
    ]
    return col_names, row_dicts


# === 兼容老 API（test 仍可用，但 result_view 已切到分桶逻辑）===

def can_merge_bundle_rows(bundle: list[dict]) -> bool:
    """老 API：保留向后兼容；新代码用 group_bundle_by_first_col."""
    groups = group_bundle_by_first_col(bundle)
    # 至少有一个非 single_row 桶含 ≥2 entries
    return any(
        k != "__single_row__" and len(v) >= 2
        for k, v in groups.items()
    )


def merge_bundle_rows(bundle: list[dict]) -> tuple[list[str], list[dict]]:
    """老 API：返回最大可合并桶."""
    groups = group_bundle_by_first_col(bundle)
    best = max(
        (v for k, v in groups.items() if k != "__single_row__" and len(v) >= 2),
        key=len,
        default=[],
    )
    return merge_group_rows(best) if best else ([], [])


def _detect_col_type_from_name(col: str) -> str:
    """轻量版 col_type 检测（只看列名，不看值）.

    与 result_table._detect_col_type 思路一致但只用 name 判断（避免循环 import）。
    """
    cl = col.lower()
    if any(k in cl for k in ("rate", "ratio", "pct", "share", "utilization", "_distribution")):
        return "rate"
    if any(k in cl for k in ("amount", "balance", "limit")):
        return "amount"
    return "count"  # 默认按整数 count 处理（千分位）


def _summary_stats(rows: list, value_col: int, col_name: str) -> tuple[str, str | None]:
    """根据 metric 类型返回 (主显, 副显) 字符串.

    rate    → ("平均 4.21%", "最近 5.83%")
    amount  → ("总计 ¥1.5M", "平均 ¥68K")
    count   → ("总计 12,345", "平均 561")
    单行    → (val_str, None)
    无效    → ("—", None)
    """
    if not rows:
        return ("—", None)
    nums = [
        r[value_col]
        for r in rows
        if value_col < len(r)
        and isinstance(r[value_col], (int, float))
        and r[value_col] is not None
    ]
    if not nums:
        return ("—", None)

    col_type = _detect_col_type_from_name(col_name)

    if len(nums) == 1:
        return (_format_value(nums[0]), None)

    avg = sum(nums) / len(nums)

    if col_type == "rate":
        latest = nums[-1]
        return (
            f"平均 {_format_value(avg)}",
            f"最近 {_format_value(latest)}",
        )
    else:  # amount / count
        total = sum(nums)
        return (
            f"总计 {_format_value(total)}",
            f"平均 {_format_value(avg)}",
        )


def _detect_value_col_idx(columns: list[str], rows: list) -> int:
    """检测哪一列是数值列。
    单列 → 0；多列 → 跳过时间/分类列，返回最右数值列索引。
    """
    if not columns:
        return 0
    if len(columns) == 1:
        return 0
    # 多列时：第一行最后一个数值列就是 metric 值（time/cat 在前，value 在尾）
    if rows and len(rows[0]) >= 2:
        # 倒序找第一个 numeric 值
        for i in range(len(rows[0]) - 1, -1, -1):
            v = rows[0][i]
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return i
    return len(columns) - 1


def _sparkline_option(values: list[float]) -> dict:
    """ECharts mini-line（sparkline）option，无坐标轴只画趋势."""
    return {
        "grid": {"top": 5, "bottom": 5, "left": 5, "right": 5},
        "xAxis": {"type": "category", "show": False, "data": list(range(len(values)))},
        "yAxis": {"type": "value", "show": False},
        "series": [{
            "type": "line", "data": values, "smooth": True,
            "symbol": "circle", "symbolSize": 4,
            "lineStyle": {"color": COLORS["primary"], "width": 2},
            "itemStyle": {"color": COLORS["primary"]},
            "areaStyle": {"color": "rgba(59, 130, 246, 0.1)"},
        }],
        "tooltip": {"trigger": "axis"},
    }


def kpi_bundle_view(result: Any) -> None:
    """multi-metric KPI grid 渲染。

    单行：大字号 KPI；多行：sparkline + 主值（最新值）.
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
                # Phase 4k T2: 优先用中文 metric_label，无则原 metric name
                display_name = entry.get("metric_label") or metric_name
                ui.label(display_name).style(
                    f"font-size: 11px; color: {COLORS['text_dim']};"
                )
                if entry.get("path") == "C":
                    ui.label("⚠ C 路径").style(
                        f"font-size: 10px; padding: 2px 6px; border-radius: 3px; "
                        f"background: {COLORS['warning_bg']}; color: {COLORS['warning']}; "
                        f"width: fit-content; margin-bottom: 4px;"
                    )
                if "error" in entry:
                    ui.label(f"⚠ {entry['error']}").style(
                        f"font-size: 12px; color: {COLORS['warning']};"
                    )
                    continue
                rows = entry.get("rows", [])
                columns = entry.get("columns", [])
                if not rows:
                    ui.label("—").style(
                        f"font-size: 32px; color: {COLORS['text_dim']};"
                    )
                    continue
                value_col = _detect_value_col_idx(columns, rows)
                col_name = columns[value_col] if value_col < len(columns) else ""
                main_text, sub_text = _summary_stats(rows, value_col, col_name)
                if len(rows) == 1:
                    # 单值 KPI：大字号
                    ui.label(main_text).style(
                        f"font-size: 32px; font-weight: bold; color: {COLORS['primary']};"
                    )
                else:
                    # 多行：主显 + 副显 + sparkline 趋势
                    with ui.column().classes("gap-0"):
                        ui.label(main_text).style(
                            f"font-size: 24px; font-weight: 700; color: {COLORS['primary']}; line-height: 1.2;"
                        )
                        if sub_text:
                            ui.label(sub_text).style(
                                f"font-size: 12px; color: {COLORS['text_dim']}; line-height: 1.2;"
                            )
                    # sparkline mini-chart
                    values = [
                        r[value_col]
                        for r in rows
                        if value_col < len(r) and isinstance(r[value_col], (int, float))
                    ]
                    if len(values) >= 2:
                        ui.echart(_sparkline_option(values)).style(
                            "width: 100%; height: 50px;"
                        )
                    # 显示首末时间轴范围
                    if len(rows[0]) > value_col:
                        # 假设第 0 列是时间/分类（不是 value 列）
                        time_idx = 0 if value_col != 0 else None
                        if time_idx is not None:
                            ui.label(
                                f"{rows[0][time_idx]} → {rows[-1][time_idx]} "
                                f"({len(rows)} 条)"
                            ).style(
                                f"font-size: 10px; color: {COLORS['text_dim']};"
                            )
