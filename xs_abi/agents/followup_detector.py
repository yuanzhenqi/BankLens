"""检测用户输入是不是延续上一次查询的追问 — Phase 4o S1.

策略：纯关键词匹配，main.py 用来决定 on_submit 走 reset_and_start 还是
trigger_query_with_context 路径。planner.j2 拿到 previous_intent 后会做
二次判断（区分 ADDITIVE / REPLACE / 全新），所以这里宽松匹配 OK。
"""
from __future__ import annotations

# ADDITIVE：保留现有 metrics + dim，追加新 metric 进 list
ADDITIVE_MARKERS: tuple[str, ...] = (
    "再加", "加上", "也要看", "也看", "还要看", "还看",
    "在这基础", "在这个基础", "顺便", "另外", "同时看",
    "并且", "且", "和", "以及",
)

# REPLACE：替换 metric/dim/time，filters 保留（针对当前结果延伸）
REPLACE_MARKERS: tuple[str, ...] = (
    "改成", "换成", "看下这群", "这群客户", "这些客户", "这批",
    "它们", "他们", "这个客群",
)


def is_followup_query(query: str) -> bool:
    """判断是否是追问（ADDITIVE 或 REPLACE 都算）.

    True → main.py 走 trigger_query_with_context（传 previous_intent + append feed）
    False → 走 handle_submit（reset feed + 新会话）
    """
    if not query:
        return False
    q = query.strip()
    return any(m in q for m in ADDITIVE_MARKERS + REPLACE_MARKERS)


def detect_intent_kind(query: str) -> str:
    """返回 'additive' / 'replace' / 'fresh'，仅用于诊断/日志."""
    if not query:
        return "fresh"
    q = query.strip()
    if any(m in q for m in ADDITIVE_MARKERS):
        return "additive"
    if any(m in q for m in REPLACE_MARKERS):
        return "replace"
    return "fresh"
