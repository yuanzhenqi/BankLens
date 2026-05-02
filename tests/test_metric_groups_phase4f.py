"""Phase 4f metric_groups 验证：3 个新 group 必须存在."""
from pathlib import Path
from xs_abi.semantic.loader import load_directory


def test_asset_quality_has_phase4f_groups():
    layer = load_directory(Path("semantic/models"))
    asset = next(d for d in layer.domains if d.domain == "asset_quality")
    groups = asset.metric_groups or {}
    assert "fpd_overview" in groups
    assert set(groups["fpd_overview"]) == {"fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"}
    assert "credit_overview" in groups
    assert set(groups["credit_overview"]) == {
        "credit_grant_amount", "credit_grant_count", "credit_utilization"
    }
    assert "disbursement_overview" in groups
    assert set(groups["disbursement_overview"]) == {
        "new_loan_amount", "disbursement_customer_count", "avg_loan_amount"
    }
