"""NiceGUI 主入口. 响应式三栏布局 — 桌面三栏 / 移动端 drawer 抽屉."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from nicegui import app, ui

from xs_abi.app.api import StateUpdate, run_query
from xs_abi.semantic.loader import load_directory

logger = logging.getLogger(__name__)

# Phase 4h M4: 启动时加载 semantic layer（全局一次性，供 quick_action_bar 使用）
_SEMANTIC_LAYER = None
try:
    _SEMANTIC_LAYER = load_directory(Path("semantic/models"))
except Exception as _e:  # noqa: BLE001
    logger.warning("[main] semantic layer load failed: %s", _e)

from xs_abi.app.components.empty_state import empty_state
from xs_abi.app.components.result_view import result_view
from xs_abi.app.components.sidebar_left import sidebar_left
from xs_abi.app.components.sidebar_right import sidebar_right
from xs_abi.app.state import AppState
from xs_abi.app.theme import COLORS


def _add_global_styles() -> None:
    """注入全局 CSS + viewport meta + AG-Grid emerald 主题."""
    # M8: viewport meta — 防止 iOS Safari 弹键盘缩放 + 正确响应式宽度
    ui.add_head_html(
        '<meta name="viewport" content="width=device-width, initial-scale=1, '
        'maximum-scale=1, user-scalable=no">'
    )
    ui.add_head_html("""
<style>
:root {
  --xs-primary: #2d8a5f;
  --xs-accent: #86c995;
  --xs-surface-2: #f4faf6;
  --xs-border: rgba(20,60,40,0.10);
}
body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; }
.tabular-nums { font-variant-numeric: tabular-nums; }

/* M7: 顶栏品牌区 — 移动端紧凑 */
.xs-brand-text { font-size: 16px; font-weight: 700; }
@media (max-width: 640px) {
  .xs-brand-text { font-size: 14px; }
}

/* M3: chip 行 flex-wrap 在窄屏自动换行 */
.xs-chip-row { flex-wrap: wrap; }

/* M4: 移动端 result card 内边距收紧 */
@media (max-width: 768px) {
  .xs-result-card-pad { padding: 12px !important; }
  .xs-kpi-grid { grid-template-columns: 1fr !important; }
}
</style>
""")
    static_dir = Path(__file__).parent / "static"
    css_file = static_dir / "aggrid_theme.css"
    if css_file.exists():
        ui.add_head_html(
            f"<link rel='stylesheet' href='/static/aggrid_theme.css'>"
        )
    app.add_static_files("/static", str(static_dir))


def _build_page() -> None:
    """每次 @ui.page("/") 触发：构建独立的 AppState + UI."""
    _add_global_styles()
    state = AppState()
    db_path = Path("duckdb/xs_abi.duckdb")
    state.semantic_layer = _SEMANTIC_LAYER

    async def handle_submit(query: str) -> None:
        state.reset_and_start(query)
        _refresh()
        async for update in run_query(query, db_path=db_path):
            if update.kind == "agent_completed":
                state.append_agent_step(update.payload)
                _refresh()
            elif update.kind == "final_result":
                state.finish_query(update.payload)
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    def on_submit(query: str) -> None:
        """Phase 4o S1: 智能分流 — 检测追加/替换词 → 走 multi-turn 路径."""
        from xs_abi.agents.followup_detector import is_followup_query
        if state.result and state.parsed_intent and is_followup_query(query):
            asyncio.create_task(_trigger_with_context(query))
        else:
            asyncio.create_task(handle_submit(query))

    async def _run_quick_action(intent, label: str) -> None:
        from xs_abi.agents.orchestrator import run_with_intent
        from xs_abi.app.api import _get_llm_client

        state.current_query = f"[控件] {label}"
        state.is_loading = True
        state.error_message = None
        state.parsed_intent = intent
        state.agent_steps.clear()
        _refresh()
        llm = _get_llm_client()
        async for update in run_with_intent(intent, label, db_path, llm):
            if update.kind == "agent_completed":
                state.append_agent_step(update.payload)
                _refresh()
            elif update.kind == "final_result":
                r = update.payload
                state.replace_latest_result(r)
                state.parsed_intent = intent
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    state.on_quick_action = _run_quick_action

    async def _trigger_with_context(new_query: str) -> None:
        from xs_abi.agents.orchestrator import run_graph
        from xs_abi.app.api import _get_llm_client, _get_vector_store

        prev_intent = state.parsed_intent
        state.append_to_feed(new_query)
        _refresh()
        llm = _get_llm_client()
        store = _get_vector_store()
        async for update in run_graph(
            new_query, db_path=db_path, llm=llm, vector_store=store,
            previous_intent=prev_intent,
        ):
            if update.kind == "agent_completed":
                state.append_agent_step(update.payload)
                _refresh()
            elif update.kind == "final_result":
                state.finish_query(update.payload)
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    state.trigger_query_with_context = _trigger_with_context

    # ============== M1: 顶栏 (header) — 桌面 + 移动端共用 ==============
    with ui.header(elevated=True).classes("items-center px-3 py-2").style(
        f"background: white; color: {COLORS['text']}; "
        f"border-bottom: 1px solid {COLORS['border']};"
        f"min-height: 56px;"
    ):
        # 左侧：☰ 汉堡（仅 < 1024px 显示）+ 品牌
        ui.button(icon="menu", on_click=lambda: left_drawer.toggle()).props(
            "flat round dense"
        ).classes("lt-lg").style(f"color: {COLORS['text']};")
        ui.label("🏦 BankLens").classes("xs-brand-text").style(
            f"color: {COLORS['primary']};"
        )

        # 中间：search input — 占满剩余空间
        ui.space()
        from xs_abi.app.components.top_search_bar import top_search_bar_inline
        top_search_bar_inline(on_submit)
        ui.space()

        # 右侧：🔍 trace 抽屉切换（仅 < 1024px 显示）
        ui.button(icon="psychology", on_click=lambda: right_drawer.toggle()).props(
            "flat round dense"
        ).classes("lt-lg").style(f"color: {COLORS['text']};").tooltip("Agent 轨迹")

    # ============== M1: 左抽屉 — 治理指标 + 收藏 + 历史 ==============
    left_drawer = ui.left_drawer(value=None, bordered=True, fixed=True).classes(
        "p-3 gap-2"
    ).style(
        f"width: 260px; background: {COLORS['bg_alt']};"
    )

    # ============== M1: 右抽屉 — Agent 轨迹 ==============
    # value=None: 桌面 (>=1024px) 自动打开 / 移动端自动收起 + 🔍 按钮打开
    right_drawer = ui.right_drawer(value=None, bordered=True, fixed=True).classes(
        "p-3 gap-1"
    ).style(
        f"width: 320px; background: {COLORS['bg_alt']};"
    )

    # ============== 主内容容器 ==============
    main_container = ui.column().classes("w-full gap-0").style(
        f"background: {COLORS['bg']}; min-height: calc(100vh - 56px);"
    )

    def _refresh() -> None:
        """重新渲染所有动态部分（drawer 内容 + 主内容）."""
        # 左抽屉
        left_drawer.clear()
        with left_drawer:
            sidebar_left(state, on_submit)

        # 右抽屉
        right_drawer.clear()
        with right_drawer:
            sidebar_right(state)

        # 主区
        main_container.clear()
        with main_container:
            if state.is_loading:
                from xs_abi.app.components.loading_view import loading_view
                loading_view(state)
            elif state.error_message:
                from xs_abi.app.components.failure_card import failure_card
                failure_card(state)
            elif state.result is not None:
                result_view(state)
            else:
                empty_state(on_submit)

    # Phase 4o S5: 暴露给 state 让 toggle chip 能主动 rerender
    state.refresh = _refresh
    _refresh()


@ui.page("/")
def index() -> None:
    _build_page()


@ui.page("/dictionary")
def dictionary_page() -> None:
    _add_global_styles()
    from xs_abi.app.pages.dictionary import render_dictionary
    render_dictionary()


@ui.page("/settings")
def settings_page() -> None:
    _add_global_styles()
    from xs_abi.app.pages.settings import render_settings
    render_settings()


def _warmup() -> None:
    """启动时预热 bge-m3 + chromadb 向量索引."""
    print("[warmup] loading bge-m3 + indexing semantic layer ...", flush=True)
    try:
        from xs_abi.app.api import _get_vector_store
        store = _get_vector_store()
        store.search_metric("warmup", top_k=1)
        print(f"[warmup] ok: {store.count_metrics()} metrics indexed", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[warmup] FAILED (服务仍可用): {e}", flush=True)


def run(host: str = "127.0.0.1", port: int = 8080, reload: bool = False) -> None:
    app.on_startup(_warmup)
    ui.run(
        host=host, port=port, title="BankLens 智能问数", reload=reload, show=False,
        storage_secret="xs_abi_local_storage_v1",
    )
