"""Entity Linker — embedding top-K 召回 + LLM 重排 + 0.7 阈值分流."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel

from xs_abi.agents.prompts import render_prompt
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.llm.base import LLMClient
from xs_abi.llm.vector_store import VectorStore

CONFIDENCE_THRESHOLD = 0.7


class _RerankResponse(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


async def link_entities(
    intent: ParsedIntent,
    vector_store: VectorStore,
    llm: LLMClient,
) -> tuple[list[LinkedMetric], Literal["A", "C"]]:
    """对 intent.metrics 每个 user term 做 embedding 召回 + LLM 重排.

    返回 (linked_metrics, path)：
    - 任一 term confidence < 0.7 → path = "C"
    - 全部 ≥ 0.7 → path = "A"
    - intent.metrics 为空 → ([], "C")
    """
    if not intent.metrics:
        return [], "C"

    linked: list[LinkedMetric] = []
    for term in intent.metrics:
        candidates = vector_store.search_metric(term, top_k=5)
        if not candidates:
            return [], "C"
        candidates_json = json.dumps(
            [{"name": c.name, "label": c.label, "synonyms": c.synonyms} for c in candidates],
            ensure_ascii=False,
        )
        rerank = await llm.complete_json(
            system="你帮用户把口语词映射到 certified metric。严格 JSON。",
            user=render_prompt("entity_linker", user_term=term, candidates_json=candidates_json),
            schema=_RerankResponse,
            temperature=0.0,
        )
        if rerank.selected is None or rerank.confidence < CONFIDENCE_THRESHOLD:
            return [], "C"
        linked.append(LinkedMetric(
            name=rerank.selected,
            confidence=rerank.confidence,
            matched_synonym=rerank.matched_synonym or term,
            reason=rerank.reason or "",
        ))
    return linked, "A"
