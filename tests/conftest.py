"""pytest 共用 fixture."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from xs_abi.llm.mock import MockEmbedder, MockLLMClient

# 加载 .env 以便集成测试能访问 LLM_API_KEY
_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    try:
        from dotenv import load_dotenv  # type: ignore
        load_dotenv(_env_path, override=False)
    except ImportError:
        pass


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_duckdb(tmp_path: Path) -> Path:
    return tmp_path / "test.duckdb"


@pytest.fixture
def mock_llm() -> MockLLMClient:
    """空 mock — 测试自己 push 响应."""
    return MockLLMClient()


@pytest.fixture
def mock_embedder() -> MockEmbedder:
    return MockEmbedder(dim=64)  # 64 dim 即可，省时


@pytest.fixture
def vcr_config():
    """vcrpy 默认配置 — 过滤 API key，cassettes 落 tests/cassettes/."""
    return {
        "filter_headers": ["authorization", "x-api-key"],
        "filter_query_parameters": ["api_key"],
        "record_mode": "once",  # 没 cassette 才录，有就重放
        "match_on": ["method", "scheme", "host", "port", "path", "body"],
    }


@pytest.fixture
def cassette_dir():
    return Path(__file__).parent / "cassettes"


@pytest.fixture
def vcr_cassette(request, vcr_config, cassette_dir):
    """按测试参数化生成 cassette 文件名；cassette 不存在时触发录制."""
    import vcr  # type: ignore

    cassette_dir.mkdir(parents=True, exist_ok=True)
    name = request.node.name.replace("[", "_").replace("]", "").replace("/", "_")
    cassette_path = cassette_dir / f"{name}.yaml"
    record_mode = os.environ.get("VCR_RECORD_MODE", "once")
    cfg = dict(vcr_config)
    cfg["record_mode"] = record_mode
    my_vcr = vcr.VCR(**cfg)
    with my_vcr.use_cassette(str(cassette_path)):
        yield cassette_path
