"""dwm view loader 单测."""
from pathlib import Path

import pytest

from xs_abi.data.views import load_registry, ViewMeta


def test_load_registry_returns_list_of_view_meta():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    assert len(reg) >= 1
    assert all(isinstance(v, ViewMeta) for v in reg)
    names = {v.name for v in reg}
    assert "dwm_disbursement" in names


def test_view_meta_fields():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    by_name = {v.name: v for v in reg}
    d = by_name["dwm_disbursement"]
    assert d.source == "dwm_disbursement.sql"
    assert "dws_loan_daily_snapshot" in d.base_tables
    assert {f.name for f in d.fields} >= {"loan_id", "cust_id", "disbursement_amount"}
