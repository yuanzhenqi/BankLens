"""Vintage D30+ 率：cumulative ever delinquent at MOB N (≥30 dpd).

业务定义：在 cohort 月放款的贷款中，到 MOB 第 N 月时，
曾经有 max(overdue_days) ≥ 30 的占比.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql

_SPEC = VintageSpec(name="vintage_d30plus_rate", dpd_threshold=30)


def compose(intent: ParsedIntent) -> str:
    return build_vintage_sql(_SPEC, intent)
