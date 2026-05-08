"""配置中心页面 — /settings."""
from __future__ import annotations

from nicegui import ui

from xs_abi.app.services.settings_store import (
    AppSettings,
    DisplaySettings,
    FavoriteSettings,
    FeedSettings,
    LLMSettings,
    get_settings,
    mask_api_key,
    save_settings,
    test_llm_connection,
)
from xs_abi.app.theme import COLORS


def render_settings() -> None:
    """渲染 /settings 页."""
    s = get_settings()

    # 顶部 bar
    with ui.row().classes("w-full items-center gap-4 p-4 border-b").style(
        f"background: {COLORS['bg_alt']};"
    ):
        ui.link("← 回到主页", "/").style(
            f"color:{COLORS['text_dim']};font-size:13px"
        )
        ui.label("⚙️ 设置").style(
            f"font-size:18px;font-weight:700;color:{COLORS['text']}"
        )

    with ui.column().classes("w-full max-w-3xl mx-auto p-6 gap-6"):
        # === 🧠 LLM 段 ===
        _render_llm_section(s.llm)
        # === 📊 显示偏好 ===
        _render_display_section(s.display)
        # === 🪟 Feed/预览 ===
        _render_feed_section(s.feed)
        # === ⭐ 收藏 ===
        _render_favorite_section(s.favorite)


def _section_header(title: str) -> None:
    ui.label(title).style(
        f"font-size:18px;font-weight:700;color:{COLORS['text']};"
        f"border-bottom:2px solid {COLORS['accent']};padding-bottom:6px;margin-top:8px"
    )


def _render_llm_section(s: LLMSettings) -> None:
    _section_header("🧠 LLM 模型配置")

    PRESET_MODELS = [
        "glm-5.1", "glm-4-plus", "kimi-k2.5", "deepseek-chat",
        "deepseek-reasoner", "qwen3-coder", "gpt-4o-mini", "gpt-5",
    ]

    model_input = ui.input("模型名 (model)", value=s.model).classes("w-full").props("outlined dense")
    with ui.row().classes("gap-2 flex-wrap").style("margin-top:-8px"):
        for preset in PRESET_MODELS:
            ui.button(
                preset,
                on_click=lambda p=preset: model_input.set_value(p),
            ).props("flat dense no-caps").style(
                f"font-size:11px;color:{COLORS['primary']};border:1px solid {COLORS['accent']};"
                f"border-radius:4px;padding:2px 8px;"
            )

    base_input = ui.input("Base URL", value=s.base_url).classes("w-full").props("outlined dense")

    # API key — masked display + editable input
    masked = mask_api_key(s.api_key)
    with ui.row().classes("w-full items-center gap-2"):
        api_input = ui.input(
            "API Key",
            value=s.api_key,
            password=True,
            password_toggle_button=True,
        ).classes("flex-1").props("outlined dense")
        if masked:
            ui.label(f"当前: {masked}").style(
                f"color:{COLORS['text_dim']};font-size:11px;font-family:monospace"
            )

    with ui.row().classes("w-full gap-4"):
        timeout_input = ui.number(
            "超时秒数", value=s.timeout, min=5, max=300,
        ).classes("flex-1").props("outlined dense")
        retries_input = ui.number(
            "最大重试", value=s.max_retries, min=0, max=5,
        ).classes("flex-1").props("outlined dense")

    # 测试连接 + 保存
    with ui.row().classes("gap-2 mt-4"):
        async def _on_test() -> None:
            ui.notify("正在测试...", type="info")
            new_s = LLMSettings(
                model=model_input.value or s.model,
                base_url=base_input.value or s.base_url,
                api_key=api_input.value or s.api_key,
                timeout=int(timeout_input.value or 30),
                max_retries=int(retries_input.value or 2),
            )
            ok, msg = await test_llm_connection(new_s)
            ui.notify(msg, type="positive" if ok else "negative", multi_line=True, timeout=8000)

        def _on_save() -> None:
            from xs_abi.app.services.settings_store import update_settings
            update_settings(llm={
                "model": model_input.value or s.model,
                "base_url": base_input.value or s.base_url,
                "api_key": api_input.value or s.api_key,
                "timeout": int(timeout_input.value or 30),
                "max_retries": int(retries_input.value or 2),
            })
            ui.notify("✓ LLM 配置已保存", type="positive")

        ui.button("🔌 测试连接", on_click=_on_test).props("color=secondary")
        ui.button("💾 保存", on_click=_on_save).props("color=primary")


def _render_display_section(s: DisplaySettings) -> None:
    _section_header("📊 显示偏好")

    grain = ui.radio(
        {"day": "日", "month": "月", "quarter": "季"},
        value=s.default_granularity,
    ).props("inline").classes("mt-2")
    show_labels = ui.switch("默认显示数据标签", value=s.show_data_labels)

    def _on_save() -> None:
        from xs_abi.app.services.settings_store import update_settings
        update_settings(display={
            "default_granularity": grain.value,
            "show_data_labels": show_labels.value,
        })
        ui.notify("✓ 显示偏好已保存", type="positive")

    ui.button("💾 保存", on_click=_on_save).classes("mt-2").props("color=primary")


def _render_feed_section(s: FeedSettings) -> None:
    _section_header("🪟 Feed/预览")

    with ui.row().classes("w-full gap-4"):
        max_cards = ui.number(
            "Feed 卡片上限", value=s.max_cards, min=2, max=15,
        ).classes("flex-1").props("outlined dense")
        preview_rows = ui.number(
            "数据预览行数", value=s.preview_max_rows, min=10, max=500,
        ).classes("flex-1").props("outlined dense")

    def _on_save() -> None:
        from xs_abi.app.services.settings_store import update_settings
        update_settings(feed={
            "max_cards": int(max_cards.value or 5),
            "preview_max_rows": int(preview_rows.value or 50),
        })
        ui.notify("✓ Feed 设置已保存", type="positive")

    ui.button("💾 保存", on_click=_on_save).classes("mt-2").props("color=primary")


def _render_favorite_section(s: FavoriteSettings) -> None:
    _section_header("⭐ 收藏")

    max_count = ui.number(
        "收藏上限", value=s.max_count, min=10, max=200,
    ).classes("w-1/2").props("outlined dense")

    def _on_save() -> None:
        from xs_abi.app.services.settings_store import update_settings
        update_settings(favorite={"max_count": int(max_count.value or 50)})
        ui.notify("✓ 收藏设置已保存", type="positive")

    ui.button("💾 保存", on_click=_on_save).classes("mt-2").props("color=primary")
