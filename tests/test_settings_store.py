"""Phase 4m: settings store."""
import json
from pathlib import Path

import pytest

from xs_abi.app.services import settings_store
from xs_abi.app.services.settings_store import (
    AppSettings,
    LLMSettings,
    get_settings,
    mask_api_key,
    save_settings,
    update_settings,
)


@pytest.fixture(autouse=True)
def isolate_settings(tmp_path, monkeypatch):
    """每个测试用临时 settings.json，避免污染."""
    test_path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", test_path)
    monkeypatch.setattr(settings_store, "_cache", None)
    yield
    monkeypatch.setattr(settings_store, "_cache", None)


def test_get_settings_returns_default_on_first_load():
    s = get_settings()
    # model 来自 env 或硬编码默认
    assert isinstance(s.llm.model, str)
    assert len(s.llm.model) > 0
    assert s.feed.max_cards == 5


def test_save_and_reload(tmp_path, monkeypatch):
    test_path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", test_path)
    monkeypatch.setattr(settings_store, "_cache", None)

    s = AppSettings(llm=LLMSettings(model="custom-model", api_key="sk-XXX", base_url="http://x"))
    save_settings(s)

    # 清缓存，重新从文件加载
    monkeypatch.setattr(settings_store, "_cache", None)
    reloaded = get_settings()
    assert reloaded.llm.model == "custom-model"


def test_update_partial():
    update_settings(llm={"model": "gpt-5"})
    assert get_settings().llm.model == "gpt-5"


def test_update_preserves_other_sections():
    update_settings(feed={"max_cards": 10})
    assert get_settings().feed.max_cards == 10
    # llm 不该被清
    assert get_settings().llm.model  # 非空


def test_mask_api_key():
    # last 4 chars of "sk-fake-test-key-DEMOFAKE" are "FAKE"
    assert mask_api_key("sk-fake-test-key-DEMOFAKE") == "sk-f...FAKE"
    assert mask_api_key("") == ""
    assert mask_api_key("short") == "***"


def test_validation_max_cards_range():
    with pytest.raises(Exception):
        AppSettings(feed={"max_cards": 100})  # > 15


def test_settings_json_atomic_write(tmp_path, monkeypatch):
    """save_settings 用 tmp + replace 原子写入."""
    test_path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", test_path)
    monkeypatch.setattr(settings_store, "_cache", None)
    s = AppSettings(llm=LLMSettings(model="x", api_key="y", base_url="z"))
    save_settings(s)
    assert test_path.exists()
    data = json.loads(test_path.read_text())
    assert data["llm"]["model"] == "x"
    # tmp 文件应已清理
    tmp = test_path.with_suffix(".tmp")
    assert not tmp.exists()
