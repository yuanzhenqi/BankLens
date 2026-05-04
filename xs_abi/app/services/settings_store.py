"""配置中心 — server-side 持久化设置.

存储位置：data/settings.json
启动时 _get_llm_client / orchestrator / result_view 等从这里读，回退到 env / 硬编码默认.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


_SETTINGS_PATH = Path("data/settings.json")


class LLMSettings(BaseModel):
    model: str = "glm-5.1"
    base_url: str = "https://api.example.com/v1"
    api_key: str = ""           # 编辑时含完整值；持久化也存原文（与 .env 一致）
    timeout: int = Field(default=30, ge=5, le=300)
    max_retries: int = Field(default=2, ge=0, le=5)


class DisplaySettings(BaseModel):
    default_granularity: str = "month"  # day / month / quarter
    show_data_labels: bool = False


class FeedSettings(BaseModel):
    max_cards: int = Field(default=5, ge=2, le=15)
    preview_max_rows: int = Field(default=50, ge=10, le=500)


class FavoriteSettings(BaseModel):
    max_count: int = Field(default=50, ge=10, le=200)


class AppSettings(BaseModel):
    llm: LLMSettings = Field(default_factory=LLMSettings)
    display: DisplaySettings = Field(default_factory=DisplaySettings)
    feed: FeedSettings = Field(default_factory=FeedSettings)
    favorite: FavoriteSettings = Field(default_factory=FavoriteSettings)


def _load_from_env() -> AppSettings:
    """启动时如果 settings.json 不存在，从 env 构造一份默认（首次启动）."""
    return AppSettings(
        llm=LLMSettings(
            model=os.environ.get("LLM_MODEL", "glm-5.1"),
            base_url=os.environ.get("LLM_BASE_URL", "https://api.example.com/v1"),
            api_key=os.environ.get("LLM_API_KEY", ""),
            timeout=int(os.environ.get("LLM_TIMEOUT", "30")),
            max_retries=int(os.environ.get("LLM_MAX_RETRIES", "2")),
        ),
    )


_cache: Optional[AppSettings] = None


def get_settings() -> AppSettings:
    """读 settings.json；缺失则从 env 构造并保存."""
    global _cache
    if _cache is not None:
        return _cache
    if _SETTINGS_PATH.exists():
        try:
            data = json.loads(_SETTINGS_PATH.read_text(encoding="utf-8"))
            _cache = AppSettings(**data)
            return _cache
        except Exception:  # noqa: BLE001
            pass
    _cache = _load_from_env()
    save_settings(_cache)
    return _cache


def save_settings(settings: AppSettings) -> None:
    """原子写入 data/settings.json."""
    global _cache
    _SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(settings.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(_SETTINGS_PATH)
    _cache = settings


def update_settings(**kwargs) -> AppSettings:
    """部分更新（dict-merge）."""
    cur = get_settings()
    new_data = cur.model_dump()
    for section_key, values in kwargs.items():
        if section_key in new_data:
            new_data[section_key] = {**new_data[section_key], **values}
    new = AppSettings(**new_data)
    save_settings(new)
    return new


def mask_api_key(key: str) -> str:
    """sk-X9...AbCd 这样脱敏（仅末 4 位）."""
    if not key:
        return ""
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


async def test_llm_connection(llm_settings: LLMSettings) -> tuple[bool, str]:
    """测试连接 — 用临时 LLMClient 发一个 ping.

    返回 (success, message)。
    成功: (True, "✓ 连接成功 (model=glm-5.1, latency=890ms)")
    失败: (False, "✗ 连接失败: <error>")
    """
    import time
    from xs_abi.llm.openai_compat import OpenAICompatClient
    from pydantic import BaseModel as _BaseModel

    if not llm_settings.api_key:
        return (False, "✗ API Key 未填")
    if not llm_settings.base_url:
        return (False, "✗ Base URL 未填")

    client = OpenAICompatClient(
        base_url=llm_settings.base_url,
        api_key=llm_settings.api_key,
        model=llm_settings.model,
        timeout=min(float(llm_settings.timeout), 15.0),  # 测试超时短一点
        max_retries=1,
    )

    class _Ping(_BaseModel):
        msg: str

    t0 = time.time()
    try:
        resp = await client.complete_json(
            system='Reply with JSON {"msg":"ok"}',
            user="ping",
            schema=_Ping,
            temperature=0.0,
        )
        latency = int((time.time() - t0) * 1000)
        return (
            True,
            f"✓ 连接成功 (model={llm_settings.model}, latency={latency}ms, resp={resp.msg!r})",
        )
    except Exception as e:  # noqa: BLE001
        return (False, f"✗ 连接失败: {type(e).__name__}: {e}")
