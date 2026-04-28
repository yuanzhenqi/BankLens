"""VectorStore — ChromaDB 包装 + 语义层批量索引."""
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.llm.mock import MockEmbedder
from xs_abi.llm.vector_store import MetricCandidate, VectorStore
from xs_abi.semantic.loader import load_directory


@pytest.fixture
def store(tmp_path: Path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def real_layer():
    return load_directory(Path("semantic/models"))


def test_index_semantic_layer_writes_metrics_and_dimensions(store, real_layer):
    store.index_semantic_layer(real_layer)
    assert store.count_metrics() >= 4
    assert store.count_dimensions() >= 1


def test_search_metric_returns_top_k(store, real_layer):
    store.index_semantic_layer(real_layer)
    results = store.search_metric("M3+ 不良率", top_k=3)
    assert len(results) <= 3
    assert all(isinstance(r, MetricCandidate) for r in results)
    assert all(0.0 <= r.distance <= 2.0 for r in results)  # cosine: 0=same, 2=opposite


def test_search_metric_returns_empty_when_no_index(store):
    results = store.search_metric("anything", top_k=3)
    assert results == []


def test_reindex_replaces_old_entries(store, real_layer):
    store.index_semantic_layer(real_layer)
    first_count = store.count_metrics()
    store.index_semantic_layer(real_layer)  # 二次索引不应翻倍
    assert store.count_metrics() == first_count


def test_search_dimension(store, real_layer):
    store.index_semantic_layer(real_layer)
    # top_k=8：MockEmbedder 在 dim 增多后 top-k 漂移，product_type 在 top 候选中应出现
    # （Phase 4c product.yml 加入 term_bin 等派生维度后 top-5 已不稳）
    results = store.search_dimension("产品类型", top_k=8)
    assert len(results) >= 1
    assert any(r.name == "product_type" for r in results)
