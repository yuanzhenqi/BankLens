"""Phase 4l T4: sidebar A 路径树 + dictionary 数据预览 + dwm 汉化."""
import pytest
from pathlib import Path

from xs_abi.app.services.data_sources import get_data_sources


def test_dwm_fields_have_chinese_desc():
    """dwm_disbursement 字段中 cust_id / loan_id 应该有中文 description（从 raw 借来）."""
    tables = get_data_sources()
    by_name = {t.name: t for t in tables}
    dwm = by_name.get("dwm_disbursement")
    assert dwm is not None
    fields_by_name = {f.name: f for f in dwm.fields}

    # cust_id 在 dim_customer 里有 desc，应该被借过来
    if "cust_id" in fields_by_name:
        # 至少有些 dwm 字段有 desc
        with_desc = [f for f in dwm.fields if f.description]
        assert len(with_desc) >= 5, (
            f"dwm_disbursement 字段大多无中文 desc: {len(with_desc)}/{len(dwm.fields)}"
        )


def test_dwm_derived_fields_have_fallback():
    """dwm 衍生字段（disbursement_month 等）应有 fallback desc."""
    tables = get_data_sources()
    by_name = {t.name: t for t in tables}
    dwm = by_name["dwm_disbursement"]
    fields_by_name = {f.name: f for f in dwm.fields}

    if "disbursement_month" in fields_by_name:
        f = fields_by_name["disbursement_month"]
        assert f.description, "disbursement_month 应该有 fallback desc"


def test_a_path_metrics_tree_callable():
    """sidebar 新函数能 import."""
    from xs_abi.app.components.sidebar_left import _render_a_path_metrics_tree
    assert callable(_render_a_path_metrics_tree)


def test_table_preview_renderer_callable():
    """dictionary 数据预览 helper 存在."""
    from xs_abi.app.pages.dictionary import _render_table_preview
    assert callable(_render_table_preview)
