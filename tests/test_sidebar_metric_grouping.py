"""Phase 4n S3: sidebar 治理指标自动归组."""
from dataclasses import dataclass

from xs_abi.app.components.sidebar_left import _group_metrics_by_pattern


@dataclass
class _M:
    name: str
    label: str = ""
    description: str = ""


def test_fpd_rates_get_grouped():
    metrics = [
        _M(name="fpd_d1_rate", label="D1+ 首逾率"),
        _M(name="fpd_d7_rate", label="D7+ 首逾率"),
        _M(name="fpd_d30_rate", label="D30+ 首逾率"),
    ]
    out = _group_metrics_by_pattern(metrics)
    assert len(out) == 1
    kind, label, members, chips = out[0]
    assert kind == "group"
    assert label == "首逾率"
    assert [m.name for m in members] == ["fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"]
    assert chips == ["D1+", "D7+", "D30+"]


def test_overdue_rates_get_grouped():
    metrics = [
        _M(name="overdue_rate_m1", label="M1+ 在逾率"),
        _M(name="overdue_rate_m3", label="M3+ 在逾率"),
    ]
    out = _group_metrics_by_pattern(metrics)
    assert len(out) == 1
    assert out[0][0] == "group"
    assert out[0][1] == "在逾率"
    assert out[0][3] == ["M1+", "M3+"]


def test_single_member_not_grouped():
    """只有 1 条匹配的不合并."""
    metrics = [
        _M(name="fpd_d7_rate", label="D7+ 首逾率"),
        _M(name="new_loan_amount", label="放款金额"),
    ]
    out = _group_metrics_by_pattern(metrics)
    assert len(out) == 2
    assert all(e[0] == "single" for e in out)


def test_unmatched_metrics_remain_single():
    """没匹配模式的 metric 保持 single."""
    metrics = [
        _M(name="new_loan_amount", label="放款金额"),
        _M(name="approval_rate", label="审批通过率"),
    ]
    out = _group_metrics_by_pattern(metrics)
    assert len(out) == 2
    assert out[0][0] == "single"
    assert out[0][1] == "放款金额"


def test_mixed_grouped_and_single():
    metrics = [
        _M(name="new_loan_amount", label="放款金额"),
        _M(name="fpd_d1_rate", label="D1+ 首逾率"),
        _M(name="fpd_d7_rate", label="D7+ 首逾率"),
        _M(name="fpd_d30_rate", label="D30+ 首逾率"),
        _M(name="approval_rate", label="审批通过率"),
    ]
    out = _group_metrics_by_pattern(metrics)
    # 1 group + 2 single
    assert len(out) == 3
    kinds = [e[0] for e in out]
    assert kinds.count("group") == 1
    assert kinds.count("single") == 2


def test_chips_sorted_by_threshold():
    """chip 按阈值数字排序（不是字母序），D1 D7 D30 不能变成 D1 D30 D7."""
    metrics = [
        _M(name="fpd_d30_rate", label="x"),
        _M(name="fpd_d1_rate", label="x"),
        _M(name="fpd_d7_rate", label="x"),
    ]
    out = _group_metrics_by_pattern(metrics)
    assert out[0][3] == ["D1+", "D7+", "D30+"]
