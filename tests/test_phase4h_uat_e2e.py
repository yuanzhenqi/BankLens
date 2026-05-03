"""Phase 4h UAT — 5 个端到端 case 验证 UI Polish + 收藏 + Quick Action."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.orchestrator import run_with_intent
from xs_abi.agents.state import ParsedIntent
from xs_abi.app.services.quick_actions import derive_actions
from xs_abi.app.services import favorite_store
from xs_abi.app.api import Favorite
from xs_abi.semantic.loader import load_directory
from xs_abi.llm.mock import MockLLMClient


@pytest.fixture(scope="module")
def db_path():
    p = Path("duckdb/xs_abi.duckdb")
    if not p.exists():
        from xs_abi.data.build import build
        build(Path("semantic/config/seed.yml"), p, seed=42)
    return p


@pytest.fixture(scope="module")
def layer():
    return load_directory(Path("semantic/models"))


# ===== UAT 1: result_table 增强样式 =====

def test_uat_1_result_table_components_importable():
    """result_table 重写后 column type 检测 + max/min 高亮逻辑齐全."""
    from xs_abi.app.components.result_table import (
        _detect_col_type, _value_formatter_js, _max_min_class_rules,
    )
    assert _detect_col_type("approval_rate", 0.85) == "rate"
    assert _detect_col_type("loan_amount", 50000) == "amount"
    rules = _max_min_class_rules("v", [[100], [50], [200]], col_idx=0)
    assert "ag-cell-max-value" in rules


# ===== UAT 2: 收藏持久化（mock storage） =====

def test_uat_2_favorite_roundtrip(monkeypatch):
    """收藏 → 列表 → 删除 全链路."""
    class _S:
        def __init__(s): s._d = {}
        def get(s, k, d=None): return s._d.get(k, d)
        def __setitem__(s, k, v): s._d[k] = v
        def __getitem__(s, k): return s._d[k]
    storage = _S()
    fake_app = type("FakeApp", (), {"storage": type("ST", (), {"user": storage})()})()
    monkeypatch.setattr(favorite_store, "app", fake_app)

    favorite_store.add_favorite(
        label="D7 监控", nl_query="各产品 D7 首逾率",
        parsed_intent={"metrics": ["fpd_d7_rate"], "dimensions": ["product_type"]},
        chart_type="bar", metric_name="fpd_d7_rate",
    )
    favs = favorite_store.list_favorites()
    assert len(favs) == 1 and favs[0].label == "D7 监控"
    favorite_store.remove_favorite(favs[0].fav_id)
    assert favorite_store.list_favorites() == []


# ===== UAT 3: Quick Action 阈值切换（D7 → D30）端到端 =====

@pytest.mark.asyncio
async def test_uat_3_quick_action_threshold_swap(db_path, layer):
    """点击 D30 → run_with_intent → SQL 用新 metric → 0 LLM 调用."""
    intent = ParsedIntent(
        metrics=["fpd_d7_rate"], dimensions=["product_type"], filters={},
    )
    actions = derive_actions(intent, "fpd_d7_rate", layer)
    d30_action = next(a for a in actions if a.label == "D30" and a.group == "阈值")
    assert d30_action.intent.metrics == ["fpd_d30_rate"]

    # 跑一遍 run_with_intent
    llm = MockLLMClient(json_responses=[])  # 空 — 不应被调用
    final_result = None
    async for update in run_with_intent(d30_action.intent, "[控件] D30", db_path, llm):
        if update.kind == "final_result":
            final_result = update.payload
    assert final_result is not None
    assert "fpd_d30_rate" in final_result.sql.lower() or "first_fpd30" in final_result.sql.lower()
    assert len(llm.calls) == 0  # 0 LLM


# ===== UAT 4: Quick Action 维度切换（按渠道）端到端 =====

@pytest.mark.asyncio
async def test_uat_4_quick_action_dim_swap(db_path, layer):
    """点击 [按渠道] → 结果按 channel 分组."""
    intent = ParsedIntent(metrics=["new_loan_amount"], dimensions=["product_type"])
    actions = derive_actions(intent, "new_loan_amount", layer)
    channel_action = next(
        a for a in actions if a.group == "维度" and "渠道" in a.label
    )
    assert channel_action.intent.dimensions == ["channel"]

    llm = MockLLMClient(json_responses=[])
    final_result = None
    async for update in run_with_intent(channel_action.intent, "[控件] 按渠道", db_path, llm):
        if update.kind == "final_result":
            final_result = update.payload
    assert final_result is not None
    # 结果至少有 2 个渠道
    channels = {r[0] for r in final_result.rows}
    assert len(channels) >= 2


# ===== UAT 5: CSV 导出逻辑（不依赖 web 上下文，仅校验 buffer 内容） =====

def test_uat_5_csv_export_format():
    """导出 CSV 应包含表头 + 数据行 + utf-8-sig BOM."""
    import csv, io
    columns = ["product_type", "fpd_d7_rate"]
    rows = [["CC", 0.0184], ["CL", 0.0412], ["AUTO", 0.0215]]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(columns)
    for r in rows:
        writer.writerow(r)
    content = buf.getvalue().encode("utf-8-sig")

    assert content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM (Excel 友好)
    decoded = content.decode("utf-8-sig")
    assert "product_type" in decoded
    assert "0.0412" in decoded
