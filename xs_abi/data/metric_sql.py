"""向后兼容 manifest/verify 的 lambda 字典.

实际 SQL 拼装委托给 xs_abi.data.metrics.COMPOSERS — 单一 SOT.

Phase 4a 之前：每个 metric 在这里写一个 lambda，与 agents 路径用的模板二者
独立维护，approval_rate 修复时不得不改两遍.
Phase 4a 后：单一来源，shim 仅做 filters dict → ParsedIntent 翻译.
"""
from __future__ import annotations

import calendar
from typing import Callable

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics import COMPOSERS


def _filters_to_intent(name: str, filters: dict) -> ParsedIntent:
    """把 Phase 1 manifest/verify 用的 filters dict 转成 ParsedIntent."""
    business = {
        k: v for k, v in filters.items()
        if k not in ("stat_date", "month")
    }
    tr: dict[str, str] | None = None
    if "stat_date" in filters:
        d = filters["stat_date"]
        tr = {"start": d, "end": d}
    elif "month" in filters:
        m = filters["month"]  # 'YYYY-MM'
        y, mn = m.split("-")
        last = calendar.monthrange(int(y), int(mn))[1]
        tr = {"start": f"{m}-01", "end": f"{m}-{last:02d}"}
    return ParsedIntent(metrics=[name], filters=business, time_range=tr)


def _scalar_sql(name: str, filters: dict) -> str:
    return COMPOSERS[name](_filters_to_intent(name, filters))


METRIC_SQL: dict[str, Callable[[dict], str]] = {
    name: (lambda f, _n=name: _scalar_sql(_n, f))
    for name in COMPOSERS
}
