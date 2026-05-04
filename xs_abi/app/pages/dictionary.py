"""数据字典页 — 双 Tab：指标 / 数据表."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nicegui import ui

from xs_abi.app.theme import COLORS
from xs_abi.app.services.data_sources import get_data_sources, DataSourceTable
from xs_abi.semantic.loader import load_directory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _matches_query(metric: Any, query: str) -> bool:
    """metric 名/label/同义词任一含 query → match。query 空 → match all."""
    if not query:
        return True
    q = query.lower().strip()
    if q in metric.name.lower():
        return True
    if q in metric.label.lower():
        return True
    if any(q in syn.lower() for syn in (metric.synonyms or [])):
        return True
    return False


def _get_query_param(key: str) -> str | None:
    """从 NiceGUI request 拿 query string 参数 — best-effort."""
    try:
        from nicegui import context  # type: ignore[attr-defined]
        request = context.client.request
        if request and request.query_params:
            return request.query_params.get(key)
    except Exception:  # noqa: BLE001
        pass
    return None


# ---------------------------------------------------------------------------
# Page entry point
# ---------------------------------------------------------------------------

def render_dictionary() -> None:
    """渲染数据字典页（双 Tab：指标 / 数据表）."""
    # 顶部 header
    with ui.row().classes("w-full items-center gap-3 p-3").style(
        f"border-bottom: 1px solid {COLORS['border']};"
    ):
        ui.icon("library_books", size="24px").style(f"color: {COLORS['primary']};")
        ui.label("数据字典").style(
            f"font-size: 18px; font-weight: bold; color: {COLORS['text']};"
        )
        ui.link("← 返回查询", "/").classes("ml-4")

    # 解析 query string ?table=xxx
    target_table = _get_query_param("table")

    with ui.tabs().classes("w-full") as tabs:
        tab_metrics = ui.tab("📊 指标")
        tab_tables = ui.tab("📦 数据表")

    # 决定默认选中哪个 tab
    default_tab = tab_tables if target_table else tab_metrics

    with ui.tab_panels(tabs, value=default_tab).classes("w-full"):
        with ui.tab_panel(tab_metrics):
            _render_metrics_panel()
        with ui.tab_panel(tab_tables):
            _render_data_sources_panel(target_table)


# ---------------------------------------------------------------------------
# Tab 1 — Metrics panel (preserved existing logic)
# ---------------------------------------------------------------------------

def _render_metrics_panel() -> None:
    """指标面板 — 复用原有逻辑."""
    layer = load_directory(Path("semantic/models"))

    state = {"selected_metric": None, "search": ""}
    detail_area = ui.column().classes("w-full p-4")

    def _refresh_detail() -> None:
        detail_area.clear()
        with detail_area:
            m = state["selected_metric"]
            if m is None:
                ui.label("从左侧选择 metric 查看详情").style(
                    f"color: {COLORS['text_dim']};"
                )
                return
            ui.label(m.label).style(
                f"font-size: 20px; font-weight: bold; color: {COLORS['text']};"
            )
            ui.label(f"name: {m.name} | type: {m.type}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px;"
            )
            ui.separator()
            if m.description:
                ui.label(m.description).style(f"color: {COLORS['text']};")
            if m.synonyms:
                ui.label(f"同义词: {', '.join(m.synonyms)}").style(
                    f"color: {COLORS['text_dim']}; font-size: 12px;"
                )
            ui.separator()
            ui.label("SQL").style("font-weight: bold; margin-top: 8px;")
            if m.type == "simple" and m.sql:
                ui.code(m.sql, language="sql").classes("w-full")
            elif m.type == "ratio" and m.numerator and m.denominator:
                ui.label("分子:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.numerator.sql, language="sql").classes("w-full")
                ui.label("分母:").style(f"color: {COLORS['text_dim']};")
                ui.code(m.denominator.sql, language="sql").classes("w-full")
            elif m.type == "cohort":
                ui.label(f"sql_template: {m.sql_template}").style(
                    f"color: {COLORS['text_dim']};"
                )
                ui.label(f"requires_params: {m.requires_params}").style(
                    f"color: {COLORS['text_dim']};"
                )
            ui.separator()
            ui.label("valid_dimensions").style("font-weight: bold; margin-top: 8px;")
            ui.label(", ".join(m.valid_dimensions) or "—")
            if m.business_rules:
                ui.separator()
                ui.label("business_rules").style("font-weight: bold; margin-top: 8px;")
                for rule in m.business_rules:
                    ui.label(f"• {rule}").style(f"color: {COLORS['text']};")
            ui.separator()
            owner = m.owner or "—"
            certified_str = "✓ certified" if m.certified else "✗ not certified"
            ui.label(f"{certified_str} | version: {m.version} | owner: {owner}").style(
                f"color: {COLORS['text_dim']}; font-size: 12px; margin-top: 8px;"
            )

    def _on_select(metric: Any) -> None:
        state["selected_metric"] = metric
        _refresh_detail()

    with ui.row().classes("w-full"):
        # 左侧树（含搜索）
        with ui.column().classes("w-72 p-2 gap-2 overflow-auto").style(
            f"border-right: 1px solid {COLORS['border']}; height: calc(100vh - 120px);"
        ):
            tree_area = ui.column().classes("w-full gap-1")

            def _refresh_tree() -> None:
                tree_area.clear()
                with tree_area:
                    for d in layer.domains:
                        matched_metrics = [
                            m for m in d.metrics
                            if _matches_query(m, state["search"])
                        ]
                        if not matched_metrics and state["search"]:
                            continue
                        ui.label(f"{d.domain} ({len(matched_metrics)})").style(
                            f"font-weight: bold; color: {COLORS['text']}; "
                            f"margin-top: 8px;"
                        )
                        for m in matched_metrics:
                            (
                                ui.button(
                                    f"  • {m.name}",
                                    on_click=lambda metric=m: _on_select(metric),
                                )
                                .props("flat dense no-caps align=left")
                                .classes("w-full justify-start")
                                .style("font-size: 12px;")
                            )

            def _on_search(e: Any) -> None:
                state["search"] = e.value
                _refresh_tree()

            ui.input(
                placeholder="搜 metric / 同义词",
                on_change=_on_search,
            ).props("dense outlined").classes("w-full")

            _refresh_tree()

        # 主区详情面板
        detail_area.classes("flex-1")

    _refresh_detail()


# ---------------------------------------------------------------------------
# Tab 2 — Data sources panel
# ---------------------------------------------------------------------------

def _render_data_sources_panel(target_table: str | None = None) -> None:
    """数据表面板 — 左树 dwm/raw 分组 + 右详情字段表."""
    tables = get_data_sources()
    dwm = [t for t in tables if t.layer == "dwm"]
    raw = [t for t in tables if t.layer == "raw"]
    by_name = {t.name: t for t in tables}

    # 默认选中：query string 给的，或 dwm 第一个
    initial = by_name.get(target_table) if target_table else (dwm[0] if dwm else None)

    with ui.row().classes("w-full").style("min-height: 80vh; gap: 0;"):
        # 左树
        with ui.column().classes("p-4 border-r overflow-auto").style(
            f"width: 280px; min-width: 280px; height: 80vh; "
            f"background: {COLORS['bg_alt']};"
        ):
            ui.input("搜索表...").classes("w-full mb-2").props("dense outlined")

            ui.label(f"📊 DWM 宽表 ({len(dwm)})").style(
                f"font-weight:700;color:{COLORS['text']};margin-top:8px;font-size:12px"
            )
            for t in dwm:
                ui.button(
                    t.name,
                    on_click=lambda tt=t: show_table(tt),
                ).props("flat dense").classes("w-full").style(
                    "font-family:monospace;font-size:12px;"
                    "justify-content:flex-start;text-align:left"
                )

            ui.label(f"📦 原始表 ({len(raw)})").style(
                f"font-weight:700;color:{COLORS['text']};margin-top:16px;font-size:12px"
            )
            for t in raw:
                ui.button(
                    t.name,
                    on_click=lambda tt=t: show_table(tt),
                ).props("flat dense").classes("w-full").style(
                    "font-family:monospace;font-size:12px;"
                    "justify-content:flex-start;text-align:left"
                )

        # 右详情容器（在 row 内创建 — 修 P4l T2 的布局 bug）
        detail_container = ui.column().classes("flex-1 p-6 overflow-auto").style(
            "min-width: 0;"  # critical for flex children
        )

        def show_table(t: DataSourceTable) -> None:
            detail_container.clear()
            with detail_container:
                _render_table_detail(t)

        with detail_container:
            if initial:
                _render_table_detail(initial)
            else:
                ui.label("（点击左侧表查看字段详情）").style(
                    f"color: {COLORS['text_dim']}; font-style: italic;"
                )


def _render_table_detail(table: DataSourceTable) -> None:
    """右详情面板 — 表名 + description + grain + 字段表."""
    # 顶部
    with ui.row().classes("items-baseline gap-2 mb-2"):
        ui.label(table.name).style(
            f"font-size: 24px; font-weight: 700; color: {COLORS['text']};"
            " font-family: monospace;"
        )
        layer_color = COLORS["primary"] if table.layer == "dwm" else COLORS["text_dim"]
        ui.badge(table.layer.upper()).style(
            f"background: {layer_color}; color: white; padding: 2px 8px;"
            " border-radius: 4px; font-size: 10px;"
        )

    if table.description:
        ui.label(table.description).style(
            f"color: {COLORS['text_dim2']}; font-size: 13px;"
        )

    if table.grain:
        ui.label(f"粒度：{table.grain}").style(
            f"color: {COLORS['text_dim']}; font-size: 12px; margin-top: 4px;"
        )

    if not table.fields:
        ui.label("（无字段元数据）").style(
            f"color: {COLORS['text_dim']}; font-style: italic; margin-top: 16px;"
        )
        return

    ui.label(f"字段 ({len(table.fields)})").style(
        f"font-size: 14px; font-weight: 700; color: {COLORS['text']};"
        " margin-top: 24px; margin-bottom: 8px;"
    )

    rows = [
        {"name": f.name, "type": f.type, "description": f.description or ""}
        for f in table.fields
    ]
    ui.aggrid({
        "columnDefs": [
            {
                "field": "name",
                "headerName": "字段名",
                "cellClass": "font-mono",
                "sortable": True,
                "filter": True,
                "minWidth": 180,
            },
            {
                "field": "type",
                "headerName": "类型",
                "minWidth": 120,
                "sortable": True,
                "filter": True,
            },
            {
                "field": "description",
                "headerName": "说明",
                "flex": 1,
                "minWidth": 240,
                "wrapText": True,
                "autoHeight": True,
            },
        ],
        "rowData": rows,
        "domLayout": "autoHeight",
        "rowClassRules": {"ag-row-zebra": "node.rowIndex % 2 === 1"},
    }).classes("w-full ag-theme-quartz-emerald")

    # === 数据预览段 ===
    ui.separator().classes("mt-6 mb-3")
    try:
        from xs_abi.app.services.settings_store import get_settings
        _preview_max_rows = get_settings().feed.preview_max_rows
    except Exception:  # noqa: BLE001
        _preview_max_rows = 50
    ui.label(f"📋 数据预览 (Top {_preview_max_rows})").style(
        f"font-size:14px;font-weight:700;color:{COLORS['text']};margin-bottom:8px"
    )
    _render_table_preview(table.name, max_rows=_preview_max_rows)


def _render_table_preview(table_name: str, max_rows: int = 50) -> None:
    """跑 SELECT * FROM <table> LIMIT N 渲染 aggrid (emerald)."""
    import re
    import duckdb
    from pathlib import Path
    from xs_abi.app.components.result_table import build_aggrid_config

    db_path = Path("duckdb/xs_abi.duckdb")
    if not db_path.exists():
        ui.label("（DB 未构建，无数据可预览）").style(
            f"color:{COLORS['text_dim']};font-style:italic"
        )
        return

    # SQL 注入防护：table_name 必须是合法标识符
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        ui.label(f"（非法表名: {table_name}）").style(
            f"color:{COLORS.get('warning', '#f59e0b')}"
        )
        return

    try:
        con = duckdb.connect(str(db_path), read_only=True)
        df = con.execute(f"SELECT * FROM {table_name} LIMIT {int(max_rows)}").fetchdf()
        con.close()
        # datetime 列序列化
        for col in df.columns:
            if hasattr(df[col].dtype, "kind") and df[col].dtype.kind == "M":
                df[col] = df[col].dt.strftime("%Y-%m-%d")
    except Exception as e:  # noqa: BLE001
        ui.label(f"（预览失败：{e}）").style(
            f"color:{COLORS.get('warning', '#f59e0b')};font-size:12px"
        )
        return

    if df.empty:
        ui.label("（表为空）").style(
            f"color:{COLORS['text_dim']};font-style:italic"
        )
        return

    cols = list(df.columns)
    rows_data = [list(r) for r in df.itertuples(index=False)]

    cfg = build_aggrid_config(cols, rows_data)
    cfg["domLayout"] = "normal"  # 固定高度
    ui.label(f"显示前 {len(rows_data)} 行").style(
        f"font-size:11px;color:{COLORS['text_dim']};margin-bottom:6px"
    )
    ui.aggrid(cfg).classes("w-full ag-theme-quartz-emerald").style("height: 400px;")
