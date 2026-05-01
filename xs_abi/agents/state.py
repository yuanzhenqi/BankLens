"""QueryState + 子 schema — LangGraph 节点之间共享的全局状态."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ParsedIntent(_Base):
    """Planner 输出 — 用户 query 的结构化意图."""
    metrics: list[str]
    dimensions: list[str] = Field(default_factory=list)
    filters: dict[str, str] = Field(default_factory=dict)
    time_range: dict[str, str] | None = None  # {"start": "2026-03-01", "end": "2026-03-31"}
    granularity: Literal["day", "month", "quarter"] | None = None


class LinkedMetric(_Base):
    """Entity Linker 输出 — 用户词到 certified metric 的映射."""
    name: str
    confidence: float
    matched_synonym: str
    reason: str


class AgentStep(_Base):
    """与 Phase 2 app/api.AgentStep 字段对齐 — 不在此处重写定义.

    Phase 2 用 dataclass，Phase 3 用 Pydantic（同字段同语义）；
    orchestrator 在最后转成 dataclass 给前端.
    """
    name: str
    duration_ms: int
    status: Literal["success", "running", "pending", "failed"]
    summary: str
    detail: dict = Field(default_factory=dict)


class QueryState(_Base):
    user_query: str
    parsed_intent: ParsedIntent | None = None
    linked_metrics: list[LinkedMetric] = Field(default_factory=list)
    sql_path: Literal["A", "C"] | None = None
    generated_sql: str | None = None
    composer_rationale: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[list] = Field(default_factory=list)
    execution_error: str | None = None
    chart_type: str | None = None
    chart_option: dict | None = None
    agent_trace: list[AgentStep] = Field(default_factory=list)
    refine_count: int = 0
    validator_passed: bool | None = None         # NEW
    validation_error: str | None = None          # NEW
    kpi_bundle: list[dict] | None = None  # Phase 4e: 多 metric 并行执行结果
