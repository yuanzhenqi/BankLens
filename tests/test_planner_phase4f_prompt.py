"""Phase 4f: planner.j2 应识别新 metric 名."""
from __future__ import annotations

from pathlib import Path

from xs_abi.agents.prompts import render_prompt


def test_planner_prompt_contains_phase4f_metrics():
    """planner.j2 渲染后应含 Phase 4f 13 个新 metric 名 + 4 个 metric_group 触发词."""
    rendered = render_prompt("planner", user_query="dummy")
    expected = [
        # 新 metric 名 — FPD rates
        "fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate",
        # 新 metric 名 — FPD counts
        "fpd_d1_count", "fpd_d7_count", "fpd_d30_count",
        # 在逾
        "current_overdue_count", "overdue_balance",
        # 授信
        "credit_grant_amount", "credit_grant_count", "credit_utilization",
        # 放款客户
        "disbursement_customer_count", "first_disbursement_customer_count",
        # 触发词（中文）
        "首逾", "在逾", "授信", "放款情况",
    ]
    missing = [name for name in expected if name not in rendered]
    assert missing == [], f"planner.j2 缺少识别项: {missing}"


def test_planner_prompt_phase4f_raw_file():
    """直接读文件内容，确保 Phase 4f 块存在（不依赖 Jinja 渲染）."""
    content = Path(
        "/Volumes/Macmini_exp/XS_ABI/xs_abi/agents/prompts/planner.j2"
    ).read_text(encoding="utf-8")
    assert "Phase 4f" in content, "planner.j2 缺少 Phase 4f 识别块"
    assert "fpd_d30_rate" in content
    assert "credit_utilization" in content
    assert "disbursement_customer_count" in content
