"""左侧栏：A 路径治理指标 + 收藏 + 对话历史（Phase 4n 输入框上移到顶部 search bar）."""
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

        # Phase 4n: 底部输入框移除（迁到顶部 sticky search bar，更醒目）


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


_GROUP_PATTERNS = [
    # (regex, group_label, chip_format) — chip_format 用 {n} 替换正则 group(1)
    (r"^fpd_d(\d+)_rate$", "首逾率", "D{n}+"),
    (r"^fpd_d(\d+)_count$", "首逾笔数", "D{n}+"),
    (r"^overdue_rate_m(\d+)$", "在逾率", "M{n}+"),
]


def _group_metrics_by_pattern(metrics):
    """按命名规则归组：相同前缀且 ≥2 条的合并成 1 组（首逾率 D1/D7/D30）.

    返回 [(kind, label, members, chip_fmt), ...]：
    - kind="single" → 单条 metric
    - kind="group" → 合并组，members 是 list[Metric]
    """
    import re as _re
    out = []
    handled: set[str] = set()
    for pat_str, group_label, chip_fmt in _GROUP_PATTERNS:
        pat = _re.compile(pat_str)
        members = [(m, pat.match(m.name)) for m in metrics if pat.match(m.name)]
        if len(members) >= 2:
            sorted_members = sorted(
                members, key=lambda mm: int(mm[1].group(1)),
            )
            out.append(("group", group_label,
                        [mm[0] for mm in sorted_members],
                        [chip_fmt.format(n=mm[1].group(1)) for mm in sorted_members]))
            for mm in members:
                handled.add(mm[0].name)
    for m in metrics:
        if m.name not in handled:
            out.append(("single", m.label or m.name, [m], None))
    return out


def _render_a_path_metrics_tree(state, on_submit) -> None:
    """渲染 A 路径治理指标列表（按域分组，仅 certified=True）.

    Phase 4n S3: 同前缀指标自动归组（如 D1/D7/D30 首逾率合并成 1 行 + chip）.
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
        a_metrics = [
            m for m in d.metrics
            if m.certified and m.name in composers_set
        ]
        if not a_metrics:
            continue
        domain_label = DOMAIN_LABELS.get(d.domain, d.domain)
        grouped = _group_metrics_by_pattern(a_metrics)
        with ui.expansion(
            f"{domain_label} ({len(a_metrics)})",
            icon="folder", value=False,
        ).classes("w-full"):
            for entry in grouped:
                kind, label, members, chips = entry
                if kind == "single":
                    m = members[0]
                    btn = ui.button(
                        m.label or m.name,
                        on_click=lambda lab=(m.label or m.name): on_submit(lab),
                    ).props("flat dense align=left").classes("w-full").style(
                        f"font-size:12px;color:{COLORS['text']};"
                        f"justify-content:flex-start;text-align:left"
                    )
                    if m.description:
                        btn.tooltip(m.description)
                else:
                    with ui.row().classes("w-full items-center gap-1").style(
                        "padding:2px 4px"
                    ):
                        ui.label(label).style(
                            f"font-size:12px;color:{COLORS['text']};flex:1"
                        )
                        for member, chip_label in zip(members, chips):
                            ui.button(
                                chip_label,
                                on_click=lambda lab=(member.label or member.name):
                                    on_submit(lab),
                            ).props("flat dense size=sm").style(
                                f"font-size:10px;min-width:auto;padding:0 6px;"
                                f"color:{COLORS['primary']};border:1px solid {COLORS['border']};"
                                f"border-radius:4px"
                            ).tooltip(member.description or member.label or member.name)
