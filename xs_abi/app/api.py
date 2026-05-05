"""Phase 3 query API — 委托给 LangGraph orchestrator.

StateUpdate / QueryResult / AgentStep 数据契约保持 Phase 2 形态（前端零改动）.
内部实现从 Phase 2 mock 切到真 LLM 编排.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Literal, Optional

from pydantic import BaseModel

from xs_abi.semantic.loader import load_directory


# ============== Data contracts (Phase 2 兼容，前端 import 这些) ==============


class Favorite(BaseModel):
    """收藏的查询元数据."""
    fav_id: str
    label: str            # 用户起的名字
    nl_query: str         # 原始 NL 输入
    parsed_intent: dict   # ParsedIntent.model_dump()（snapshot）
    chart_type: str       # 收藏时的图表类型
    metric_name: str      # 主 metric 名
    created_at: str       # ISO datetime


@dataclass
class AgentStep:
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = field(default_factory=dict)


@dataclass
class QueryResult:
    metric: str
    path: Literal["A", "C"]
    certified: bool
    columns: list[str]
    rows: list[list]
    sql: str
    chart_type: str
    duration_ms: int
    # Phase 4e: 多 metric 并行结果（None 或 单 metric 不走 bundle 视图）
    kpi_bundle: Optional[list[dict]] = None
    # Phase 4i T1: ParsedIntent.model_dump() snapshot（供 quick_action_bar 恢复 intent）
    parsed_intent: Optional[dict] = None
    # Phase 4k T2: 列中文 label 映射 + 主 metric 中文 label（表头 / 图表标题汉化）
    column_labels: Optional[dict] = None   # {column_name: 中文 label}
    metric_label: Optional[str] = None     # 主 metric 的中文 label（卡片/chart 标题用）
    # Phase 4n R1: 用户原始问句 — feed 历史卡显示原文（不再"历史 #N"占位）
    query: str = ""


@dataclass
class StateUpdate:
    kind: Literal["agent_started", "agent_completed", "final_result", "error"]
    agent: Optional[str] = None
    payload: object = None


# ============== 客户端工厂（测试可 patch 此处） ==============

def _get_llm_client():
    from xs_abi.llm.base import get_llm_client
    return get_llm_client()


def _read_stamp_safely(stamp: Path) -> float:
    """坏 stamp 文件不让 query 失败 — 返 0 触发 reindex."""
    if not stamp.exists():
        return 0.0
    try:
        text = stamp.read_text().strip()
        return float(text) if text else 0.0
    except (ValueError, OSError):
        return 0.0


def _write_stamp_atomically(stamp: Path, mtime: float) -> None:
    """原子写 — 先写 .tmp，再 os.replace 改名（POSIX 保证原子）."""
    stamp.parent.mkdir(parents=True, exist_ok=True)
    tmp = stamp.with_suffix(stamp.suffix + ".tmp")
    tmp.write_text(str(mtime))
    tmp.replace(stamp)


def _get_vector_store():
    from xs_abi.llm.vector_store import VectorStore
    store = VectorStore(persist_dir=Path("data/chroma"))

    semantic_dir = Path("semantic/models")
    yml_files = [
        p for p in semantic_dir.glob("*.yml")
        if not p.name.startswith("._")  # 过滤 macOS 资源派生文件
    ]
    if not yml_files:
        return store
    yml_mtime = max(p.stat().st_mtime for p in yml_files)
    stamp = Path("data/chroma/.semantic-mtime")
    needs_reindex = (
        store.count_metrics() == 0
        or _read_stamp_safely(stamp) < yml_mtime
    )
    if needs_reindex:
        store.index_semantic_layer(load_directory(semantic_dir))
        _write_stamp_atomically(stamp, yml_mtime)
    return store


# ============== 公共 API ==============

async def run_query(
    query: str,
    db_path: Optional[Path] = None,
) -> AsyncIterator[StateUpdate]:
    """运行用户查询；流式 yield agent 进度 + 最终结果."""
    if db_path is None:
        db_path = Path("duckdb/xs_abi.duckdb")
    from xs_abi.agents.orchestrator import run_graph

    llm = _get_llm_client()
    store = _get_vector_store()
    async for update in run_graph(query, db_path=db_path, llm=llm, vector_store=store):
        yield update


def get_metric_tree() -> list[dict]:
    """从语义层加载指标树供左侧栏展示（Phase 2 接口未变）."""
    layer = load_directory(Path("semantic/models"))
    out = []
    for d in layer.domains:
        out.append({
            "domain": d.domain,
            "label": d.description.split("：")[0] if "：" in d.description else d.domain,
            "metrics": [
                {"name": m.name, "label": m.label, "certified": m.certified}
                for m in d.metrics
            ],
        })
    return out
