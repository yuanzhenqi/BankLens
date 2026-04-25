"""pytest 共用 fixture."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.llm.mock import MockEmbedder, MockLLMClient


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
