"""NiceGUI 主入口. 三栏布局 + 反应式状态绑定."""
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
    """注入全局 CSS 变量 + 字体设置（Phase 4h emerald 主题）."""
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
</style>
""")
    # 加载 AG-Grid emerald 自定义主题 CSS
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

    # Phase 4h M4: 注入 semantic layer（只读共享，无跨用户 mutable 状态）
    state.semantic_layer = _SEMANTIC_LAYER

    async def handle_submit(query: str) -> None:
        state.reset_and_start(query)   # T4: 新会话 — 清空 feed
        _refresh()
        async for update in run_query(query, db_path=db_path):
            if update.kind == "agent_completed":
                state.append_agent_step(update.payload)
                _refresh()
            elif update.kind == "final_result":
                state.finish_query(update.payload)   # finish_query 已改成 append
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    def on_submit(query: str) -> None:
        asyncio.create_task(handle_submit(query))

    # Phase 4h M4: quick action 回调 — 用已知 intent 短路走 run_with_intent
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
                print(
                    f"[quick_action] received result: metric={r.metric} chart={r.chart_type} "
                    f"rows={len(r.rows)} kpi_bundle={'有' if r.kpi_bundle else '无'} "
                    f"parsed_intent={r.parsed_intent}",
                    flush=True,
                )
                state.replace_latest_result(r)
                state.parsed_intent = intent  # 强制同步（防止旧 multi-metric intent 残留）
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    state.on_quick_action = _run_quick_action

    # Phase 4h M4: 长尾"继续问"回调 — 带 previous_intent 上下文重走 planner
    async def _trigger_with_context(new_query: str) -> None:
        from xs_abi.agents.orchestrator import run_graph
        from xs_abi.app.api import _get_llm_client, _get_vector_store

        prev_intent = state.parsed_intent
        state.append_to_feed(new_query)   # T4: append 不 reset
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
                state.finish_query(update.payload)   # T4: finish_query 已改成 append
                _refresh()
            elif update.kind == "error":
                state.fail_query(str(update.payload))
                _refresh()
                break

    state.trigger_query_with_context = _trigger_with_context

    main_container = ui.row().classes("w-screen h-screen gap-0").style(
        f"background: {COLORS['bg']}; overflow: hidden;"
    )

    def _refresh() -> None:
        """重新渲染整个页面（Phase 2 简化做法）."""
        main_container.clear()
        with main_container:
            sidebar_left(state, on_submit)
            with ui.column().classes("flex-1 h-full overflow-auto").style(
                "min-width: 0;"  # critical for flex children to shrink
            ):
                if state.is_loading:
                    with ui.column().classes(
                        "w-full h-full items-center justify-center gap-2"
                    ):
                        ui.spinner(size="32px")
                        ui.label("正在生成...").style(
                            f"font-size: 13px; color: {COLORS['text_dim']};"
                        )
                elif state.error_message:
                    from xs_abi.app.components.failure_card import failure_card
                    failure_card(state)
                elif state.result is not None:
                    result_view(state)
                else:
                    empty_state(on_submit)
            sidebar_right(state)

    _refresh()


@ui.page("/")
def index() -> None:
    _build_page()


@ui.page("/dictionary")
def dictionary_page() -> None:
    from xs_abi.app.pages.dictionary import render_dictionary
    render_dictionary()


@ui.page("/settings")
def settings_page() -> None:
    from xs_abi.app.pages.settings import render_settings
    render_settings()


def _warmup() -> None:
    """启动时预热 bge-m3 + chromadb 向量索引，避免首次 query 报 RustBindingsAPI / 1032 等一过性错误.

    把昂贵的初始化（1.3GB 模型加载 + 索引重建）从 P50 计时里挪走.
    """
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
        host=host, port=port, title="XS_ABI 智能问数", reload=reload, show=False,
        storage_secret="xs_abi_local_storage_v1",  # NiceGUI per-browser cookie storage
    )
