"""左侧栏：底表库 + 收藏 + 对话历史 + 输入框."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS, density


def sidebar_left(state: AppState, on_submit: Callable[[str], None]) -> None:
    """渲染左侧 240px 栏."""
    with ui.column().classes("h-full p-3 gap-2 overflow-auto").style(
        f"width: {density['sidebar_left']}px; "
        f"background: {COLORS['bg_alt']}; "
        f"border-right: 1px solid {COLORS['border']};"
    ):
        # 数据字典入口
        (
            ui.link("📚 数据字典", "/dictionary")
            .style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['primary']}; "
                f"text-decoration: none; margin-bottom: 8px;"
            )
        )

        # 底表库
        _render_data_sources_tree(state)

        # 收藏段
        _render_favorites_section(state, on_submit)

        # 对话历史
        if state.history:
            (
                ui.label("💬 最近问过")
                .style(
                    f"font-size: 11px; font-weight: 600; "
                    f"color: {COLORS['text_dim']}; "
                    f"text-transform: uppercase; margin-top: 12px; margin-bottom: 4px;"
                )
            )
            for h in reversed(state.history):
                (
                    ui.button(h, on_click=lambda q=h: on_submit(q))
                    .props("flat dense align=left")
                    .classes("w-full")
                    .style(
                        f"font-size: 11px; color: {COLORS['text_dim']}; "
                        f"justify-content: flex-start;"
                    )
                )

        # 底部输入框
        ui.space()
        with ui.row().classes("w-full mt-2"):
            input_box = (
                ui.input(placeholder="问点什么... (Enter 提交)")
                .props("outlined dense")
                .classes("w-full")
                .style("font-size: 12px;")
            )
            input_box.on("keydown.enter", lambda: _submit(input_box, on_submit))


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""


def _render_favorites_section(state: AppState, on_submit: Callable[[str], None]) -> None:
    from xs_abi.app.services.favorite_store import list_favorites, remove_favorite

    ui.label("⭐ 收藏").style(
        f"font-size:13px;font-weight:700;color:{COLORS['text_dim']};margin-top:12px"
    )

    favs = list_favorites()
    if not favs:
        ui.label("（点击结果右上角 ⭐ 收藏）").style(
            f"font-size:12px;color:{COLORS['text_dim']};font-style:italic"
        )
        return

    for fav in favs[:10]:  # 仅显示最近 10 个
        with ui.row().classes("w-full items-center justify-between gap-1 hover:bg-gray-50 cursor-pointer rounded px-2 py-1"):
            ui.label(fav.label).style(
                f"font-size:13px;color:{COLORS['text']};flex:1;overflow:hidden;text-overflow:ellipsis"
            ).on("click", lambda f=fav: _replay_favorite(state, f, on_submit)).tooltip(fav.nl_query)
            ui.button("×", on_click=lambda f=fav: _delete_fav(state, f)) \
                .props("flat dense size=sm").style(f"color:{COLORS['text_dim']}")


def _replay_favorite(state: AppState, fav, on_submit: Callable[[str], None]) -> None:
    """点击收藏 → 重新触发查询（用 nl_query；M3 接 run_with_intent 后改用 intent 短路）."""
    state.current_query = fav.nl_query
    on_submit(fav.nl_query)


def _delete_fav(state: AppState, fav) -> None:
    from xs_abi.app.services.favorite_store import remove_favorite
    remove_favorite(fav.fav_id)
    ui.notify(f"已删除收藏: {fav.label}", type="info")
    if hasattr(state, "refresh"):
        state.refresh()


def _render_data_sources_tree(state) -> None:
    """渲染底表库浏览 — dwm 优先展开 + raw 折叠."""
    from xs_abi.app.services.data_sources import get_data_sources

    ui.label("📦 数据底座").style(
        f"font-size:13px;font-weight:700;color:{COLORS['text_dim']};margin-top:12px"
    )

    try:
        tables = get_data_sources()
    except Exception as e:  # noqa: BLE001
        ui.label(f"（数据底座加载失败：{e}）").style(
            f"font-size:11px;color:{COLORS['text_dim']};font-style:italic"
        )
        return

    dwm = [t for t in tables if t.layer == "dwm"]
    raw = [t for t in tables if t.layer == "raw"]

    # DWM 段（默认展开）
    with ui.expansion(f"DWM 宽表 ({len(dwm)})", icon="layers", value=True).classes("w-full"):
        for t in dwm:
            _render_table_card(t)

    # Raw 段（默认折叠）
    with ui.expansion(f"原始表 ({len(raw)})", icon="table_chart", value=False).classes("w-full"):
        for t in raw:
            _render_table_card(t)


def _render_table_card(table) -> None:
    """单张表的 inline 卡 — 点击展开字段."""
    with ui.expansion(table.name, icon="storage").classes("w-full"):
        if table.description:
            ui.label(table.description).style(
                f"color:{COLORS['text_dim']};font-size:11px;padding:4px 8px"
            )
        # 字段列表 — ≤10 全显，超出折叠为提示
        fields = table.fields
        if not fields:
            ui.label("（无字段元数据）").style(
                f"color:{COLORS['text_dim']};font-size:11px;font-style:italic;padding:4px 8px"
            )
        else:
            visible = fields[:10] if len(fields) > 10 else fields
            for f in visible:
                _render_field_row(f)
            if len(fields) > 10:
                ui.label(f"... 还有 {len(fields)-10} 个字段（点 📚 进字典查看全部）").style(
                    f"color:{COLORS['text_dim']};font-size:11px;font-style:italic;padding:4px 8px"
                )
        ui.link("📚 在数据字典查看 →", f"/dictionary?table={table.name}").style(
            f"font-size:11px;padding:4px 8px;color:{COLORS['primary']}"
        )


def _render_field_row(f) -> None:
    """一行字段 — name (type) · desc."""
    with ui.row().classes("w-full items-center gap-1").style(
        "padding:2px 8px"
    ):
        ui.label(f.name).style(
            f"color:{COLORS['text']};font-family:monospace;font-size:11px"
        )
        ui.label(f"({f.type})").style(
            f"color:{COLORS['text_dim']};font-size:10px"
        )
        if f.description:
            ui.label("·").style(f"color:{COLORS['text_dim']};font-size:10px")
            ui.label(f.description).style(
                f"color:{COLORS['text_dim']};font-size:11px;flex:1;"
                f"white-space:normal;line-height:1.3"
            )
