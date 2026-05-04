"""Phase 4l T1: data_sources service."""
from xs_abi.app.services.data_sources import get_data_sources


def test_returns_dwm_and_raw():
    tables = get_data_sources()
    assert len(tables) >= 6  # 至少 6 dwm
    dwm = [t for t in tables if t.layer == "dwm"]
    raw = [t for t in tables if t.layer == "raw"]
    assert len(dwm) == 6
    assert len(raw) >= 10  # 至少 10 张 raw 表


def test_dwm_tables_first():
    tables = get_data_sources()
    layers_order = [t.layer for t in tables]
    # dwm 都在前面，raw 都在后面
    last_dwm = max(i for i, l in enumerate(layers_order) if l == "dwm")
    first_raw = min((i for i, l in enumerate(layers_order) if l == "raw"), default=999)
    assert last_dwm < first_raw, f"dwm 应该全在 raw 前: {layers_order}"


def test_dwm_has_dwm_disbursement():
    tables = get_data_sources()
    by_name = {t.name: t for t in tables}
    assert "dwm_disbursement" in by_name
    t = by_name["dwm_disbursement"]
    assert t.layer == "dwm"
    field_names = {f.name for f in t.fields}
    assert "loan_id" in field_names
    assert "disbursement_amount" in field_names


def test_raw_dim_customer_has_chinese_desc():
    """dim_customer 在 yml 里 fields 有 description，应该带过来."""
    tables = get_data_sources()
    by_name = {t.name: t for t in tables}
    cust = by_name.get("dim_customer")
    assert cust is not None
    # 至少一个字段有 description
    desc_fields = [f for f in cust.fields if f.description]
    assert desc_fields, "dim_customer 至少 1 个字段应有 description"


def test_no_duplicate_table_names():
    """跨域重复 raw 表 (如 dwd_loan_apply) 只保留 1 次."""
    tables = get_data_sources()
    names = [t.name for t in tables]
    assert len(names) == len(set(names)), "表名重复"
