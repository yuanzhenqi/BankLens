"""初始空态：用户还没问任何问题."""
from __future__ import annotations

from typing import Callable

from nicegui import ui

from xs_abi.app.theme import COLORS


def empty_state(on_submit: Callable[[str], None]) -> None:
    """渲染初始空态. on_submit(query_text) 由父组件提供."""
    with ui.column().classes("w-full h-full items-center justify-center gap-3").style(
        f"background: {COLORS['bg_alt']};"
    ):
        ui.icon("chat", size="48px").style(f"color: {COLORS['text_dim2']};")
        ui.label("问点什么？").style(
            f"font-size: 16px; font-weight: 500; color: {COLORS['text']};"
        )
        ui.label("用自然语言查 12 张银行表，30 个指标").style(
            f"font-size: 12px; color: {COLORS['text_dim']};"
        )

        # 输入框
        input_box = (
            ui.input(placeholder="例如：消费贷 M3+ 趋势按月看")
            .props("outlined dense autofocus")
            .style("width: 480px; margin-top: 12px;")
            .on("keydown.enter", lambda e: _submit(input_box, on_submit))
        )

        # 推荐 chip 行（覆盖 Phase 4c/4d/4e 新能力）
        with ui.row().classes("gap-2 mt-3 flex-wrap justify-center").style(
            "max-width: 720px;"
        ):
            for label in [
                "📊 今年三月份消费贷的不良率",   # A path KPI
                "👥 客户数按年龄段",             # 派生 dim → pie
                "📞 催收案件按 stage",           # funnel
                "📈 消费贷 vintage 表现",        # heatmap (Phase 4d)
                "💼 放款情况",                   # KPI bundle (Phase 4e Sub-3)
                "📉 model_v2 PSI 趋势",         # line（4c）
            ]:
                (
                    ui.chip(label, color="white")
                    .props("outline clickable")
                    .style(f"border-color: {COLORS['border']};")
                    .on(
                        "click",
                        # 去掉 emoji 前缀，仅传文字内容
                        lambda l=label: on_submit(
                            l.split(" ", 1)[1] if " " in l else l
                        ),
                    )
                )


def _submit(input_box, on_submit) -> None:
    text = (input_box.value or "").strip()
    if text:
        on_submit(text)
        input_box.value = ""
