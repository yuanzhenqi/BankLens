"""Embedder 包装测试 — 单例 + 离线模型."""
from __future__ import annotations

import pytest

from xs_abi.llm.embedding import Embedder, get_embedder, reset_embedder


@pytest.fixture(autouse=True)
def _reset():
    reset_embedder()
    yield
    reset_embedder()


@pytest.mark.slow
def test_embedder_real_returns_correct_dim():
    """bge-m3 真模型 1024 维（首次会下载约 1.3GB）."""
    embedder = Embedder(model_name="BAAI/bge-m3", device="cpu")
    vec = embedder.embed("消费贷不良率")
    assert len(vec) == 1024
    assert all(isinstance(x, float) for x in vec)


def test_get_embedder_returns_singleton(monkeypatch):
    from xs_abi.llm.mock import MockEmbedder

    monkeypatch.setattr("xs_abi.llm.embedding._instance", None)
    monkeypatch.setattr(
        "xs_abi.llm.embedding._build_embedder",
        lambda: MockEmbedder(dim=8),
    )
    e1 = get_embedder()
    e2 = get_embedder()
    assert e1 is e2


def test_reset_embedder_clears_singleton(monkeypatch):
    from xs_abi.llm.mock import MockEmbedder

    monkeypatch.setattr(
        "xs_abi.llm.embedding._build_embedder",
        lambda: MockEmbedder(dim=8),
    )
    e1 = get_embedder()
    reset_embedder()
    e2 = get_embedder()
    assert e1 is not e2
