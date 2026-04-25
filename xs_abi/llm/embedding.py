"""bge-m3 / sentence-transformers 包装 — 单例避免重复加载."""
from __future__ import annotations

import logging
import os
from typing import Protocol

logger = logging.getLogger(__name__)


class EmbedderProtocol(Protocol):
    def embed(self, text: str) -> list[float]: ...
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


class Embedder:
    """sentence-transformers 包装；首次加载约 1-3 秒.

    `BAAI/bge-m3` 默认 1024 维；中文 SOTA 之一，离线可用.
    """

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu") -> None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s on %s ...", model_name, device)
        self._model = SentenceTransformer(model_name, device=device)
        self.model_name = model_name

    def embed(self, text: str) -> list[float]:
        vec = self._model.encode(text, normalize_embeddings=True)
        return vec.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vecs = self._model.encode(texts, normalize_embeddings=True, batch_size=16)
        return [v.tolist() for v in vecs]


_instance: EmbedderProtocol | None = None


def _build_embedder() -> EmbedderProtocol:
    return Embedder(
        model_name=os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3"),
        device=os.environ.get("EMBEDDING_DEVICE", "cpu"),
    )


def get_embedder() -> EmbedderProtocol:
    """单例工厂 — 首次调用时加载模型."""
    global _instance
    if _instance is None:
        _instance = _build_embedder()
    return _instance


def reset_embedder() -> None:
    """测试用 — 清单例."""
    global _instance
    _instance = None
