"""验证 app/api.run_query 切到 orchestrator 后契约不变."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from xs_abi.app.api import StateUpdate, run_query
from xs_abi.agents.state import ParsedIntent
from xs_abi.llm.mock import MockEmbedder, MockLLMClient
from xs_abi.llm.vector_store import VectorStore
from xs_abi.semantic.loader import load_directory


class _Rerank(BaseModel):
    selected: str | None
    confidence: float
    matched_synonym: str = ""
    reason: str = ""


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    from xs_abi.data.build import build
    db_path = tmp_path_factory.mktemp("db") / "x.duckdb"
    build(Path("semantic/config/seed.yml"), db_path, seed=42)
    return db_path


@pytest.fixture
def store(tmp_path):
    s = VectorStore(persist_dir=tmp_path / "chroma", embedder=MockEmbedder(dim=64))
    s.index_semantic_layer(load_directory(Path("semantic/models")))
    try:
        yield s
    finally:
        s.close()


@pytest.mark.asyncio
async def test_run_query_returns_state_updates_phase3(built_db, store):
    mock = MockLLMClient(json_responses=[
        ParsedIntent(metrics=["余额"], time_range={"start": "2026-03-31", "end": "2026-03-31"}),
        _Rerank(selected="principal_balance", confidence=0.91, matched_synonym="余额", reason=""),
    ])
    with patch("xs_abi.app.api._get_llm_client", return_value=mock), \
         patch("xs_abi.app.api._get_vector_store", return_value=store):
        updates = [u async for u in run_query("在贷余额", db_path=built_db)]
    finals = [u for u in updates if u.kind == "final_result"]
    assert len(finals) == 1
    assert finals[0].payload.path == "A"
    # 仍然是 dataclass 契约（前端 isinstance 检查）
    assert hasattr(finals[0].payload, "metric")
    assert hasattr(finals[0].payload, "rows")


# ===== Phase 4a P1-5: stamp 容错 + 原子写 =====


def test_stamp_safely_reads_corrupted_file(tmp_path):
    """坏 stamp 文件 → 返 0 不抛异常."""
    from xs_abi.app.api import _read_stamp_safely
    bad = tmp_path / "stamp"
    bad.write_text("not a float at all")
    assert _read_stamp_safely(bad) == 0.0


def test_stamp_safely_reads_empty_file(tmp_path):
    from xs_abi.app.api import _read_stamp_safely
    empty = tmp_path / "stamp"
    empty.write_text("")
    assert _read_stamp_safely(empty) == 0.0


def test_stamp_safely_reads_missing_file(tmp_path):
    from xs_abi.app.api import _read_stamp_safely
    assert _read_stamp_safely(tmp_path / "nonexistent") == 0.0


def test_stamp_atomic_write_no_partial_state(tmp_path):
    """原子写：写 .tmp 再 rename，过程中不应有半写状态."""
    from xs_abi.app.api import _write_stamp_atomically
    stamp = tmp_path / "stamp"
    _write_stamp_atomically(stamp, 1234567.89)
    assert stamp.read_text() == "1234567.89"
    # tmp 文件应已 rename 走
    assert not (tmp_path / "stamp.tmp").exists()


def test_stamp_atomic_write_overwrites_existing(tmp_path):
    from xs_abi.app.api import _write_stamp_atomically
    stamp = tmp_path / "stamp"
    stamp.write_text("100.0")
    _write_stamp_atomically(stamp, 999.0)
    assert stamp.read_text() == "999.0"
