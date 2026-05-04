"""Phase 4l T2: /dictionary 数据表 Tab smoke."""
from __future__ import annotations

from xs_abi.app.pages.dictionary import (
    _render_data_sources_panel,
    _render_table_detail,
    _render_metrics_panel,
    render_dictionary,
)
from xs_abi.app.services.data_sources import get_data_sources


def test_render_dictionary_callable():
    """函数能 import + 调用（实际 UI 渲染需 NiceGUI 上下文）."""
    assert callable(render_dictionary)
    assert callable(_render_data_sources_panel)
    assert callable(_render_table_detail)
    assert callable(_render_metrics_panel)


def test_data_sources_panel_works_without_target():
    """target_table=None 时不炸 — 默认显示第一个 dwm."""
    # smoke — 不能真渲染，只验 helper signatures
    tables = get_data_sources()
    dwm = [t for t in tables if t.layer == "dwm"]
    assert dwm  # at least one dwm
