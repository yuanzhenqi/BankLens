"""ChromaDB 向量库包装 — 语义层 metric/dimension 索引."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from xs_abi.llm.embedding import EmbedderProtocol, get_embedder
from xs_abi.semantic.loader import SemanticLayer


class MetricCandidate(BaseModel):
    name: str
    label: str
    synonyms: list[str] = []
    domain: str = ""
    distance: float = 0.0


class DimensionCandidate(BaseModel):
    name: str
    label: str
    synonyms: list[str] = []
    distance: float = 0.0


class VectorStore:
    """ChromaDB Persistent client + 双 collection（metrics / dimensions）.

    支持 context manager (`with VectorStore(...) as s:`) 自动关 sqlite 句柄；
    也可显式 `close()` — 测试场景下避免 fd 泄漏导致整套 pytest 跑不动.
    """

    def __init__(
        self,
        persist_dir: Path,
        embedder: EmbedderProtocol | None = None,
    ) -> None:
        import chromadb

        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._embedder = embedder or get_embedder()
        self._metric_coll = self._client.get_or_create_collection(
            "metrics", metadata={"hnsw:space": "cosine"},
        )
        self._dim_coll = self._client.get_or_create_collection(
            "dimensions", metadata={"hnsw:space": "cosine"},
        )

    def close(self) -> None:
        """释放底层 chromadb client 持有的 sqlite 句柄."""
        client = getattr(self, "_client", None)
        if client is not None and hasattr(client, "close"):
            try:
                client.close()
            except Exception:  # noqa: BLE001 — close is best-effort
                pass

    def __enter__(self) -> "VectorStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def index_semantic_layer(self, layer: SemanticLayer) -> None:
        """重建 metric/dim 索引（每次启动跑，容忍 YAML 改动）."""
        # 全量重建避免脏数据
        self._reset_collection("metrics")
        self._reset_collection("dimensions")
        self._metric_coll = self._client.get_or_create_collection(
            "metrics", metadata={"hnsw:space": "cosine"},
        )
        self._dim_coll = self._client.get_or_create_collection(
            "dimensions", metadata={"hnsw:space": "cosine"},
        )

        metric_ids: list[str] = []
        metric_texts: list[str] = []
        metric_metas: list[dict] = []
        for d in layer.domains:
            for m in d.metrics:
                text = " ".join([m.label, m.name, *m.synonyms, m.description or ""])
                metric_ids.append(m.name)
                metric_texts.append(text)
                metric_metas.append({
                    "name": m.name,
                    "label": m.label,
                    "synonyms": "|".join(m.synonyms),
                    "domain": d.domain,
                })
        if metric_ids:
            embs = self._embedder.embed_batch(metric_texts)
            self._metric_coll.add(
                ids=metric_ids, embeddings=embs, documents=metric_texts, metadatas=metric_metas,
            )

        dim_ids: list[str] = []
        dim_texts: list[str] = []
        dim_metas: list[dict] = []
        for d in layer.domains:
            for dim in d.dimensions:
                text = " ".join([dim.label, dim.name, *dim.synonyms])
                dim_ids.append(dim.name)
                dim_texts.append(text)
                dim_metas.append({
                    "name": dim.name,
                    "label": dim.label,
                    "synonyms": "|".join(dim.synonyms),
                })
        if dim_ids:
            embs = self._embedder.embed_batch(dim_texts)
            self._dim_coll.add(
                ids=dim_ids, embeddings=embs, documents=dim_texts, metadatas=dim_metas,
            )

    def _reset_collection(self, name: str) -> None:
        try:
            self._client.delete_collection(name)
        except Exception:  # noqa: BLE001 — collection may not exist
            pass

    def count_metrics(self) -> int:
        return self._metric_coll.count()

    def count_dimensions(self) -> int:
        return self._dim_coll.count()

    def search_metric(self, query: str, top_k: int = 5) -> list[MetricCandidate]:
        if self._metric_coll.count() == 0:
            return []
        emb = self._embedder.embed(query)
        result = self._metric_coll.query(query_embeddings=[emb], n_results=top_k)
        return [
            MetricCandidate(
                name=m["name"],
                label=m["label"],
                synonyms=m["synonyms"].split("|") if m["synonyms"] else [],
                domain=m.get("domain", ""),
                distance=float(d),
            )
            for m, d in zip(result["metadatas"][0], result["distances"][0])
        ]

    def search_dimension(self, query: str, top_k: int = 5) -> list[DimensionCandidate]:
        if self._dim_coll.count() == 0:
            return []
        emb = self._embedder.embed(query)
        result = self._dim_coll.query(query_embeddings=[emb], n_results=top_k)
        return [
            DimensionCandidate(
                name=m["name"],
                label=m["label"],
                synonyms=m["synonyms"].split("|") if m["synonyms"] else [],
                distance=float(d),
            )
            for m, d in zip(result["metadatas"][0], result["distances"][0])
        ]
