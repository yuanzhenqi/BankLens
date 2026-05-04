"""左侧栏：A 路径治理指标 + 收藏 + 对话历史 + 输入框."""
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
        # 数据字典 + 设置入口
        with ui.row().classes("items-center gap-3 mb-2"):
            ui.link("📚 数据字典", "/dictionary").style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['primary']}; "
                f"text-decoration: none;"
            )
            ui.link("⚙️ 设置", "/settings").style(
                f"font-size: 11px; font-weight: 600; color: {COLORS['primary']}; "
                f"text-decoration: none;"
            )

        # A 路径治理指标树
        _render_a_path_metrics_tree(state, on_submit)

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


def _render_a_path_metrics_tree(state, on_submit) -> None:
    """渲染 A 路径治理指标列表（按域分组，仅 certified=True）.

    点击指标 label → 一键查询（on_submit 触发完整 NL2SQL 流程）.
    """
    from pathlib import Path
    from xs_abi.semantic.loader import load_directory
    from xs_abi.data.metrics import COMPOSERS

    ui.label("📊 治理指标").style(
        f"font-size:13px;font-weight:700;color:{COLORS['text_dim']};margin-top:12px"
    )

    try:
        layer = load_directory(Path("semantic/models"))
    except Exception as e:  # noqa: BLE001
        ui.label(f"（加载失败：{e}）").style(
            f"font-size:11px;color:{COLORS['text_dim']};font-style:italic"
        )
        return

    # 域 label 中文映射
    DOMAIN_LABELS = {
        "asset_quality": "资产质量",
        "credit_application": "审批/风控",
        "collection": "催收",
        "customer": "客户",
        "vintage": "Vintage 矩阵",
        "product": "产品",
    }

    composers_set = set(COMPOSERS.keys())

    for d in layer.domains:
        # 只展示该域内 certified + 在 COMPOSERS 里的（确认 A 路径覆盖）
        a_metrics = [
            m for m in d.metrics
            if m.certified and m.name in composers_set
        ]
        if not a_metrics:
            continue
        domain_label = DOMAIN_LABELS.get(d.domain, d.domain)
        with ui.expansion(
            f"{domain_label} ({len(a_metrics)})",
            icon="folder", value=False,
        ).classes("w-full"):
            for m in a_metrics:
                # 一键查询按钮
                btn = ui.button(
                    m.label or m.name,
                    on_click=lambda label=(m.label or m.name): on_submit(label),
                ).props("flat dense align=left").classes("w-full").style(
                    f"font-size:12px;color:{COLORS['text']};"
                    f"justify-content:flex-start;text-align:left"
                )
                if m.description:
                    btn.tooltip(m.description)
