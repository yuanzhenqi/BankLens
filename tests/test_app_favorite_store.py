"""favorite_store CRUD 测试.

NiceGUI app.storage.user 需 web 上下文，这里用 monkeypatch mock。
"""
from __future__ import annotations

import json

import pytest

from xs_abi.app.services import favorite_store


class _MockStorage:
    """模拟 nicegui.app.storage.user 行为."""
    def __init__(self):
        self._data = {}
    def get(self, key, default=None):
        return self._data.get(key, default)
    def __setitem__(self, key, value):
        self._data[key] = value
    def __getitem__(self, key):
        return self._data[key]


@pytest.fixture
def mock_storage(monkeypatch):
    storage = _MockStorage()
    fake_app = type("FakeApp", (), {"storage": type("Storage", (), {"user": storage})()})()
    monkeypatch.setattr(favorite_store, "app", fake_app)
    return storage


def test_list_empty(mock_storage):
    assert favorite_store.list_favorites() == []


def test_add_favorite(mock_storage):
    fav = favorite_store.add_favorite(
        label="D7 监控",
        nl_query="各产品 D7 首逾率",
        parsed_intent={"metrics": ["fpd_d7_rate"]},
        chart_type="bar",
        metric_name="fpd_d7_rate",
    )
    assert fav.label == "D7 监控"
    assert fav.fav_id  # 有 uuid
    favs = favorite_store.list_favorites()
    assert len(favs) == 1
    assert favs[0].label == "D7 监控"


def test_add_default_label_from_query(mock_storage):
    fav = favorite_store.add_favorite(
        label="",
        nl_query="一个非常长的查询" * 5,
        parsed_intent={},
        chart_type="bar",
        metric_name="m",
    )
    assert len(fav.label) <= 30


def test_remove_favorite(mock_storage):
    fav = favorite_store.add_favorite("a", "q1", {}, "bar", "m")
    favorite_store.add_favorite("b", "q2", {}, "bar", "m")
    favorite_store.remove_favorite(fav.fav_id)
    favs = favorite_store.list_favorites()
    assert len(favs) == 1
    assert favs[0].label == "b"


def test_dedup_same_label(mock_storage):
    favorite_store.add_favorite("D7", "q1", {}, "bar", "m")
    favorite_store.add_favorite("D7", "q2", {}, "bar", "m")  # 同名 → 替换
    favs = favorite_store.list_favorites()
    assert len(favs) == 1
    assert favs[0].nl_query == "q2"  # 新版本


def test_max_50(mock_storage):
    for i in range(60):
        favorite_store.add_favorite(f"fav_{i}", f"q_{i}", {}, "bar", "m")
    favs = favorite_store.list_favorites()
    assert len(favs) == 50
    # 最新的应该在前面（fav_59 是最后加的）
    assert favs[0].label == "fav_59"


def test_clear(mock_storage):
    favorite_store.add_favorite("a", "q", {}, "bar", "m")
    favorite_store.clear_favorites()
    assert favorite_store.list_favorites() == []
