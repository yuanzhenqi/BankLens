"""收藏持久化 — NiceGUI app.storage.user 封装."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from nicegui import app

from xs_abi.app.api import Favorite


_KEY = "xs_abi_favorites_v1"
_MAX_FAVORITES = 50


def list_favorites() -> list[Favorite]:
    """读取当前 user storage 中的收藏列表（按 created_at 倒序）."""
    raw = app.storage.user.get(_KEY, "[]")
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        return []
    return [Favorite(**d) for d in data]


def add_favorite(
    label: str,
    nl_query: str,
    parsed_intent: dict,
    chart_type: str,
    metric_name: str,
) -> Favorite:
    """添加一条收藏；同名会被去重（保留最新）."""
    fav = Favorite(
        fav_id=uuid.uuid4().hex[:8],
        label=label or nl_query[:30],
        nl_query=nl_query,
        parsed_intent=parsed_intent,
        chart_type=chart_type,
        metric_name=metric_name,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    favs = list_favorites()
    # 同名去重
    favs = [f for f in favs if f.label != fav.label]
    favs.insert(0, fav)
    try:
        from xs_abi.app.services.settings_store import get_settings
        max_count = get_settings().favorite.max_count
    except Exception:  # noqa: BLE001
        max_count = _MAX_FAVORITES
    favs = favs[:max_count]
    app.storage.user[_KEY] = json.dumps([f.model_dump() for f in favs])
    return fav


def remove_favorite(fav_id: str) -> None:
    favs = [f for f in list_favorites() if f.fav_id != fav_id]
    app.storage.user[_KEY] = json.dumps([f.model_dump() for f in favs])


def clear_favorites() -> None:
    app.storage.user[_KEY] = "[]"
