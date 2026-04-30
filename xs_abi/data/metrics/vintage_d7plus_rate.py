"""Vintage D7+ 率：cumulative ever delinquent at MOB N (≥7 dpd)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._vintage_builder import VintageSpec, build_vintage_sql

_SPEC = VintageSpec(name="vintage_d7plus_rate", dpd_threshold=7)


def compose(intent: ParsedIntent) -> str:
    return build_vintage_sql(_SPEC, intent)
