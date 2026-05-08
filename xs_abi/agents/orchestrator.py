"""LangGraph 编排 — 拼装 agent 节点 + Executor + 流式 events.

拓扑（Phase 4b 加 Validator + Refiner）：
  START → Planner → EntityLinker
     ├─ A: Composer → Executor → VizPicker → END
     └─ C: Composer → Validator
                          ├─ ok → Executor → VizPicker → END
                          └─ fail → Refiner → Validator (loop once)
                                       ├─ ok → Executor → VizPicker → END
                                       └─ fail (refine_count>=1) → END(error)
  Executor 失败 → 跳过 VizPicker，走 ERROR 出口

Phase 4h: run_with_intent() — 跳过 Planner+EntityLinker，直接 SQL compose → execute → viz.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import AsyncIterator, Literal

import duckdb
import pandas as pd
from langgraph.graph import END, START, StateGraph

from xs_abi.agents.entity_linker import link_entities
from xs_abi.agents.planner import plan
from xs_abi.agents.refiner import refine
from xs_abi.agents.sql_composer import compose_a, compose_c
from xs_abi.agents.state import AgentStep, ParsedIntent, QueryState
from xs_abi.agents.validator import validate
from xs_abi.agents.viz_picker import pick_viz
from xs_abi.app.api import AgentStep as AppAgentStep
from xs_abi.app.api import QueryResult, StateUpdate
from xs_abi.llm.base import LLMClient
from xs_abi.llm.vector_store import VectorStore


# ============== 모듈级 semantic layer 缓存（T3: grain auto-fill 用）==============

_LAYER_CACHE = None


def _get_cached_layer():
    """懒加载并缓存 semantic layer（进程内单例，避免每次 planner 都 IO）."""
    global _LAYER_CACHE
    if _LAYER_CACHE is None:
        from xs_abi.semantic.loader import load_directory
        _LAYER_CACHE = load_directory(Path("semantic/models"))
    return _LAYER_CACHE


def _build_column_labels(
    intent: "ParsedIntent | None",
    columns: list[str],
    layer,
) -> "tuple[dict[str, str], str | None]":
    """根据 intent 主 metric 和 columns 派生 (column_labels, metric_label).

    column_labels: {col_name: 中文 label}，覆盖 metric / dimension / time grain 三类
    metric_label: 主 metric 的中文 label（卡片标题、chart 顶部标题用）

    健壮：layer=None / intent=None / columns=空 均安全返回空。
    """
    if not layer:
        return ({}, None)
    column_labels: dict[str, str] = {}
    metric_label: str | None = None

    # 收集 layer 内所有 metric / dimension 的 name → label 映射
    metric_map: dict[str, str] = {}
    dim_map: dict[str, str] = {}
    for d in layer.domains:
        for m in d.metrics:
            metric_map[m.name] = m.label or m.name
        for dim in d.dimensions:
            dim_map[dim.name] = dim.label or dim.name

    # 为本次 columns 填 labels
    for c in (columns or []):
        if c in metric_map:
            column_labels[c] = metric_map[c]
        elif c in dim_map:
            column_labels[c] = dim_map[c]
        elif c == "month":
            column_labels[c] = "月份"
        elif c == "quarter":
            column_labels[c] = "季度"
        elif c == "day":
            column_labels[c] = "日期"
        # 其他保留原名（不写入，调用方 .get(c, c) 兜底）

    # 主 metric label
    if intent and intent.metrics:
        metric_label = metric_map.get(intent.metrics[0])

    return (column_labels, metric_label)


def _patch_default_grain(intent: ParsedIntent, layer) -> None:
    """T3: 如果 granularity=None 且第一个 metric 有 default_grain，自动补.

    规则：
    - intent.granularity 已有值 → 不覆盖
    - metric.default_grain 为 "" 或 metric 不在 layer → 不补
    - default_grain 必须在 metric.valid_grains 里（或 valid_grains 为空时也补）
    """
    if intent.granularity:
        return
    if not intent.metrics or not layer:
        return

    metric_name = intent.metrics[0]
    metric_obj = None
    for d in layer.domains:
        for m in d.metrics:
            if m.name == metric_name:
                metric_obj = m
                break
        if metric_obj:
            break

    if not metric_obj or not metric_obj.default_grain:
        return
    # 如果 valid_grains 非空，只在里面才补；如果 valid_grains=[]，也跳过
    if metric_obj.valid_grains and metric_obj.default_grain not in metric_obj.valid_grains:
        return
    if not metric_obj.valid_grains:
        return  # KPI 类（valid_grains=[]）不补
    intent.granularity = metric_obj.default_grain  # type: ignore[assignment]


# ============== 节点函数 ==============

def _make_planner_node(llm: LLMClient, previous_intent: ParsedIntent | None = None):
    async def node(state: QueryState) -> QueryState:
        t0 = time.time()
        try:
            intent = await plan(state.user_query, llm, previous_intent=previous_intent)
            # T3: grain auto-fill — 补 planner 未输出 granularity 的情况
            _patch_default_grain(intent, _get_cached_layer())
            duration = int((time.time() - t0) * 1000)
            state.parsed_intent = intent
            state.agent_trace.append(AgentStep(
                name="Planner", duration_ms=duration, status="success",
                summary=f"识别 {len(intent.metrics)} 个指标 / {len(intent.dimensions)} 个维度",
                detail={"intent": intent.model_dump()},
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Planner failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Planner", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


def _make_entity_linker_node(llm: LLMClient, vector_store: VectorStore):
    async def node(state: QueryState) -> QueryState:
        t0 = time.time()
        if state.parsed_intent is None:
            state.sql_path = "C"
            return state
        try:
            linked, path = await link_entities(state.parsed_intent, vector_store, llm)
        except Exception as e:  # noqa: BLE001 — LLM timeout / 网络问题不应该炸 LangGraph
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Entity Linker failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Entity Linker", duration_ms=duration, status="failed", summary=str(e),
            ))
            return state
        duration = int((time.time() - t0) * 1000)
        state.linked_metrics = linked
        state.sql_path = path

        # Phase 4i fix: planner 后的 grain auto-fill 在 metrics 是中文 synonym 时查不到 layer。
        # entity_linker 把 synonym 解成规范 name 后，用 layer 重新查 Metric 对象补 grain。
        if linked and state.parsed_intent:
            # 顺手把 metrics 名规范化（synonym → name），避免下游 SQL composer 找不到
            state.parsed_intent.metrics = [lm.name for lm in linked]
            if state.parsed_intent.granularity is None:
                _patch_default_grain(state.parsed_intent, _get_cached_layer())
            # Phase 4n S2: 把 dimensions 也归一化（age_group → age_bin 等）
            from xs_abi.agents.dimension_normalizer import normalize_dimensions
            normalize_dimensions(
                state.parsed_intent, linked, _get_cached_layer(),
            )

        summary = (
            f"命中 certified · {linked[0].name}" if path == "A" and linked
            else "未命中治理指标，转 C 路径"
        )
        state.agent_trace.append(AgentStep(
            name="Entity Linker", duration_ms=duration, status="success", summary=summary,
            detail={"path": path, "linked": [l.model_dump() for l in linked]},
        ))
        return state
    return node


def _make_composer_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        from xs_abi.data.metrics._builder import UnsupportedDimensions
        t0 = time.time()
        try:
            if state.sql_path == "A":
                try:
                    sql, rationale = compose_a(state.parsed_intent, state.linked_metrics)
                except UnsupportedDimensions as e:
                    state.sql_path = "C"
                    sql, rationale = await compose_c(
                        state.parsed_intent, state.user_query, llm,
                    )
                    rationale = f"A 不支持 → 降级 C · {rationale} (原因: {e})"
            else:
                sql, rationale = await compose_c(
                    state.parsed_intent, state.user_query, llm,
                )
            state.generated_sql = sql
            state.composer_rationale = rationale
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration, status="success",
                summary=rationale,
                detail={"sql": sql, "path": state.sql_path,
                        "degraded": "降级" in rationale},
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Composer failed: {e}"
            state.agent_trace.append(AgentStep(
                name="SQL Composer", duration_ms=duration,
                status="failed", summary=str(e),
            ))
        return state
    return node


def _make_validator_node(db_path: Path):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error or not state.generated_sql:
            return state
        t0 = time.time()
        result = validate(state.generated_sql, db_path)
        duration = int((time.time() - t0) * 1000)
        state.validator_passed = result.ok
        if result.ok:
            state.generated_sql = result.sql  # 可能注入 LIMIT
            state.validation_error = None
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="success",
                summary="✓ 5 项校验通过",
                detail={"sql": result.sql},
            ))
        else:
            state.validation_error = result.error
            state.agent_trace.append(AgentStep(
                name="Validator", duration_ms=duration, status="failed",
                summary=f"✗ {result.error_kind}: {(result.error or '')[:50]}",
                detail={"error": result.error, "error_kind": result.error_kind},
            ))
        return state
    return node


def _make_refiner_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        t0 = time.time()
        try:
            new_sql, rationale = await refine(
                bad_sql=state.generated_sql or "",
                error=state.validation_error or "",
                intent=state.parsed_intent,
                user_query=state.user_query,
                llm=llm,
            )
            state.generated_sql = new_sql
            state.composer_rationale = rationale
            state.refine_count += 1
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Refiner", duration_ms=duration, status="success",
                summary=rationale,
                detail={"sql": new_sql, "refine_count": state.refine_count},
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Refiner failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Refiner", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


async def _run_multi_metric_bundle(
    intent: ParsedIntent,
    db_path: Path,
    llm: LLMClient,
    user_query: str = "",
) -> tuple[list[dict], str | None, list[str]]:
    """对 intent.metrics 中每个 metric 单独跑 A 路径（C fallback per-metric）.

    返回 (kpi_bundle entries, first_sql, first_columns).
    每个成功 entry 形如 {metric, columns, rows, sql, path}.
    失败 entry 形如 {metric, error}.
    """
    from xs_abi.data.metrics import COMPOSERS
    from xs_abi.data.metrics._builder import UnsupportedDimensions

    bundle: list[dict] = []
    first_sql: str | None = None
    first_columns: list[str] = []

    for metric_name in (intent.metrics or []):
        sub_intent = intent.model_copy(update={"metrics": [metric_name]})
        a_error: str | None = None
        sub_sql: str | None = None
        path: str = "A"

        # A 路径尝试
        if metric_name in COMPOSERS:
            try:
                sub_sql = COMPOSERS[metric_name](sub_intent)
                path = "A"
            except UnsupportedDimensions as e:  # noqa: BLE001
                a_error = str(e)
                sub_sql = None
            except Exception as e:  # noqa: BLE001
                a_error = str(e)
                sub_sql = None
        else:
            a_error = f"未知 metric: {metric_name}"

        # A 失败 → C path（LLM + Validator 沙箱）
        if sub_sql is None:
            try:
                c_sql, _rationale = await compose_c(
                    sub_intent, user_query or str(intent), llm,
                )
                v = validate(c_sql, db_path)
                if not v.ok:
                    bundle.append({
                        "metric": metric_name,
                        "error": f"A: {a_error}; C: Validator 拒 ({v.error})",
                    })
                    continue
                sub_sql = v.sql
                path = "C"
            except Exception as e:  # noqa: BLE001
                bundle.append({
                    "metric": metric_name,
                    "error": f"A: {a_error}; C 失败: {e}",
                })
                continue

        # 执行 SQL
        try:
            with duckdb.connect(str(db_path), read_only=True) as con:
                df = con.execute(sub_sql).fetchdf()
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            cols = list(df.columns)
            # Phase 4k T2: 每个 entry 单独计算 column_labels / metric_label
            sub_labels, sub_metric_label = _build_column_labels(
                sub_intent, cols, _get_cached_layer()
            )
            bundle.append({
                "metric": metric_name,
                "metric_label": sub_metric_label,
                "column_labels": sub_labels,
                "columns": cols,
                "rows": df.values.tolist(),
                "sql": sub_sql,
                "path": path,
            })
            if first_sql is None:
                first_sql = sub_sql
                first_columns = cols
        except Exception as e:  # noqa: BLE001
            bundle.append({"metric": metric_name, "error": f"DuckDB 执行失败: {e}"})

    return bundle, first_sql, first_columns


def _make_executor_node(db_path: Path, llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error:
            return state
        intent = state.parsed_intent
        metrics = (intent.metrics if intent else []) or []

        # Phase 4e: 多 metric → 并行执行 + bundle 输出（A→C fallback per metric）
        if len(metrics) > 1:
            t0 = time.time()
            bundle, _first_sql, _first_cols = await _run_multi_metric_bundle(
                intent, db_path, llm, user_query=state.user_query,
            )
            duration = int((time.time() - t0) * 1000)
            state.kpi_bundle = bundle
            # 兼容现有 state：第一个成功 metric 当主结果（下游 result_view / final_result）
            primary = next((b for b in bundle if "error" not in b), None)
            if primary:
                state.columns = primary["columns"]
                state.rows = primary["rows"]
                state.generated_sql = primary["sql"]
            n_ok = sum(1 for b in bundle if "error" not in b)
            n_c = sum(1 for b in bundle if b.get("path") == "C")
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="success",
                summary=f"bundle {n_ok}/{len(bundle)} metric 成功 (C 路径 fallback: {n_c})",
            ))
            return state

        # 单 metric：原有路径不变
        if not state.generated_sql:
            return state
        t0 = time.time()
        try:
            with duckdb.connect(str(db_path), read_only=True) as con:
                df = con.execute(state.generated_sql).fetchdf()
            # Phase 4c: 日期/时间列转 ISO 字符串（避免 NiceGUI websocket JSON 序列化 Timestamp 失败）
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            state.columns = list(df.columns)
            state.rows = df.values.tolist()
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="success",
                summary=f"{len(state.rows)} 行",
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"DuckDB error: {e}"
            state.agent_trace.append(AgentStep(
                name="Executor", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


def _make_viz_picker_node(llm: LLMClient):
    async def node(state: QueryState) -> QueryState:
        if state.execution_error:
            return state
        t0 = time.time()
        try:
            result = pick_viz(
                state.columns, state.rows, state.user_query,
                llm=llm, intent=state.parsed_intent,
            )
            if asyncio.iscoroutine(result):
                chart_type, option = await result
            else:
                chart_type, option = result
            state.chart_type = chart_type
            state.chart_option = option
            duration = int((time.time() - t0) * 1000)
            state.agent_trace.append(AgentStep(
                name="Viz Picker", duration_ms=duration, status="success",
                summary=f"自动选型 → {chart_type}",
            ))
        except Exception as e:  # noqa: BLE001
            duration = int((time.time() - t0) * 1000)
            state.execution_error = f"Viz Picker failed: {e}"
            state.agent_trace.append(AgentStep(
                name="Viz Picker", duration_ms=duration, status="failed", summary=str(e),
            ))
        return state
    return node


# ============== 路由 ==============

def _route_after_linker(state: QueryState) -> Literal["composer", "end_error"]:
    return "end_error" if state.execution_error else "composer"


def _route_after_composer(state: QueryState) -> Literal["validator", "executor", "end_error"]:
    """C 路径过 Validator；A 路径直接 Executor."""
    if state.execution_error:
        return "end_error"
    if state.sql_path == "A":
        return "executor"
    return "validator"


def _route_after_validator(state: QueryState) -> Literal["executor", "refiner", "end_error"]:
    if state.execution_error:
        return "end_error"
    if state.validator_passed:
        return "executor"
    if state.refine_count >= 1:
        return "end_error"
    return "refiner"


def _route_after_executor(state: QueryState) -> Literal["viz", "end_error"]:
    return "end_error" if state.execution_error else "viz"


# ============== Graph 构造 ==============

def build_graph(
    llm: LLMClient,
    vector_store: VectorStore,
    db_path: Path,
    previous_intent: ParsedIntent | None = None,
):
    g = StateGraph(QueryState)
    g.add_node("planner", _make_planner_node(llm, previous_intent=previous_intent))
    g.add_node("entity_linker", _make_entity_linker_node(llm, vector_store))
    g.add_node("composer", _make_composer_node(llm))
    g.add_node("validator", _make_validator_node(db_path))
    g.add_node("refiner", _make_refiner_node(llm))
    g.add_node("executor", _make_executor_node(db_path, llm))
    g.add_node("viz_picker", _make_viz_picker_node(llm))

    g.add_edge(START, "planner")
    g.add_edge("planner", "entity_linker")
    g.add_conditional_edges(
        "entity_linker", _route_after_linker,
        {"composer": "composer", "end_error": END},
    )
    g.add_conditional_edges(
        "composer", _route_after_composer,
        {"validator": "validator", "executor": "executor", "end_error": END},
    )
    g.add_conditional_edges(
        "validator", _route_after_validator,
        {"executor": "executor", "refiner": "refiner", "end_error": END},
    )
    g.add_edge("refiner", "validator")  # Refiner 后回 Validator 复检
    g.add_conditional_edges(
        "executor", _route_after_executor,
        {"viz": "viz_picker", "end_error": END},
    )
    g.add_edge("viz_picker", END)
    return g.compile()


# ============== 公共 API：流式 events ==============

async def run_graph(
    query: str,
    db_path: Path,
    llm: LLMClient | None = None,
    vector_store: VectorStore | None = None,
    previous_intent: ParsedIntent | None = None,
) -> AsyncIterator[StateUpdate]:
    if llm is None:
        from xs_abi.llm.base import get_llm_client
        llm = get_llm_client()
    if vector_store is None:
        from xs_abi.llm.vector_store import VectorStore as _VS
        vector_store = _VS(persist_dir=Path("data/chroma"))

    graph = build_graph(
        llm=llm, vector_store=vector_store, db_path=db_path,
        previous_intent=previous_intent,
    )
    initial = QueryState(user_query=query)

    name_map = {
        "planner": "Planner",
        "entity_linker": "Entity Linker",
        "composer": "SQL Composer",
        "validator": "Validator",
        "refiner": "Refiner",
        "executor": "Executor",
        "viz_picker": "Viz Picker",
    }

    last_state: QueryState | None = None
    async for event in graph.astream_events(initial, version="v2"):
        kind = event["event"]
        node_name = event.get("name", "")
        ui_name = name_map.get(node_name)
        if not ui_name:
            continue
        if kind == "on_chain_start":
            yield StateUpdate(kind="agent_started", agent=ui_name)
        elif kind == "on_chain_end":
            output = event["data"].get("output")
            if isinstance(output, QueryState):
                last_state = output
                step = output.agent_trace[-1] if output.agent_trace else None
                if step is not None:
                    yield StateUpdate(
                        kind="agent_completed",
                        agent=ui_name,
                        payload=AppAgentStep(
                            name=step.name,
                            duration_ms=step.duration_ms,
                            status=step.status,
                            summary=step.summary,
                            detail=step.detail,
                        ),
                    )

    if last_state is None:
        yield StateUpdate(kind="error", payload="orchestrator returned no state")
        return
    if last_state.execution_error:
        yield StateUpdate(kind="error", payload=last_state.execution_error)
        return
    if last_state.validator_passed is False and last_state.refine_count >= 1:
        # Validator 用尽 retry 仍失败：把 validator_error 当 fatal 报上去
        yield StateUpdate(
            kind="error",
            payload=f"Validator rejected (after refine): {last_state.validation_error}",
        )
        return

    metric = last_state.linked_metrics[0].name if last_state.linked_metrics else "unknown"
    # Phase 4k T2: 注入 column_labels / metric_label
    col_labels, m_label = _build_column_labels(
        last_state.parsed_intent, last_state.columns, _get_cached_layer()
    )
    yield StateUpdate(
        kind="final_result",
        payload=QueryResult(
            metric=metric,
            path=last_state.sql_path or "C",
            certified=last_state.sql_path == "A",
            columns=last_state.columns,
            rows=last_state.rows,
            sql=last_state.generated_sql or "",
            chart_type=last_state.chart_type or "table",
            duration_ms=sum(s.duration_ms for s in last_state.agent_trace),
            kpi_bundle=last_state.kpi_bundle,
            # T1: 写入 parsed_intent snapshot 供 quick_action_bar 恢复
            parsed_intent=last_state.parsed_intent.model_dump() if last_state.parsed_intent else None,
            column_labels=col_labels or None,
            metric_label=m_label,
            query=query,
        ),
    )


# ============== Phase 4h: Quick Action 入口 ==============

async def run_with_intent(
    intent: ParsedIntent,
    nl_query_label: str,
    db_path: Path,
    llm: LLMClient,
) -> AsyncIterator[StateUpdate]:
    """跳过 planner+entity_linker，直接 SQL compose → execute → viz.

    用于"上下文式控件"场景：用户点击 D7→D30 切换按钮，
    intent 已经在前端拼好（替换了 metric），无需再走 NL 解析。

    nl_query_label: 仅用于显示（如 "[控件] 各产品 D30 首逾率"），不参与解析。

    A 路径（metric 在 COMPOSERS 中）不调用 LLM。
    """
    t_start = time.time()
    metrics = intent.metrics or []

    # === Multi-metric KPI bundle path ===
    if len(metrics) > 1:
        bundle, first_sql, first_cols = await _run_multi_metric_bundle(
            intent, db_path, llm, user_query=nl_query_label,
        )
        first_entry = next((e for e in bundle if "error" not in e), None)
        if first_entry is None:
            err = "; ".join(e.get("error", "?") for e in bundle if "error" in e)
            yield StateUpdate(kind="error", payload=f"multi-metric bundle 全部失败: {err}")
            return
        n_ok = sum(1 for e in bundle if "error" not in e)
        n_c = sum(1 for e in bundle if e.get("path") == "C")
        yield StateUpdate(
            kind="agent_completed",
            agent="Executor",
            payload=AppAgentStep(
                name="Executor",
                duration_ms=int((time.time() - t_start) * 1000),
                status="success",
                summary=f"bundle {n_ok}/{len(bundle)} metric 成功 (C 路径 fallback: {n_c})",
                detail={"metrics": metrics},
            ),
        )
        # Phase 4k T2: 注入 column_labels / metric_label（multi-metric bundle 用第一个 entry 的）
        first_col_labels = first_entry.get("column_labels") or {}
        first_metric_label = first_entry.get("metric_label")
        yield StateUpdate(
            kind="final_result",
            payload=QueryResult(
                metric=first_entry["metric"],
                path=first_entry.get("path", "A"),
                certified=(first_entry.get("path", "A") == "A"),
                columns=first_entry["columns"],
                rows=first_entry["rows"],
                sql=first_entry["sql"],
                chart_type="line",  # KPI bundle 视图自己管渲染，不走 viz_picker
                duration_ms=int((time.time() - t_start) * 1000),
                kpi_bundle=bundle,
                parsed_intent=intent.model_dump() if intent else None,
                column_labels=first_col_labels or None,
                metric_label=first_metric_label,
                query=nl_query_label,
            ),
        )
        return

    # === Single-metric path（原有逻辑）===
    from xs_abi.data.metrics import COMPOSERS
    from xs_abi.data.metrics._builder import UnsupportedDimensions

    # ---- SQL Compose ----
    metric_name = (metrics or [None])[0]
    sql: str | None = None
    compose_path: Literal["A", "C"] = "A"
    compose_error: str | None = None

    if metric_name and metric_name in COMPOSERS:
        try:
            sql = COMPOSERS[metric_name](intent)
            compose_path = "A"
        except UnsupportedDimensions as e:
            # 降级 C 路径
            compose_path = "C"
            compose_error = str(e)
            sql = None
        except Exception as e:  # noqa: BLE001
            compose_path = "C"
            compose_error = str(e)
            sql = None
    else:
        compose_path = "C"
        compose_error = f"metric '{metric_name}' not in COMPOSERS"

    if sql is None:
        # C 路径 — LLM 生成
        try:
            sql, _rationale = await compose_c(intent, nl_query_label, llm)
        except Exception as e:  # noqa: BLE001
            yield StateUpdate(
                kind="error",
                payload=f"SQL Composer (C path) failed: {e}",
            )
            return

    yield StateUpdate(
        kind="agent_completed",
        agent="SQL Composer",
        payload=AppAgentStep(
            name="SQL Composer",
            duration_ms=int((time.time() - t_start) * 1000),
            status="success",
            summary=f"{'A' if compose_path == 'A' else 'C'} 路径 · {metric_name or 'unknown'}",
            detail={"sql": sql, "path": compose_path, "degraded": compose_error is not None},
        ),
    )

    # ---- Validate (C 路径才需要) ----
    if compose_path == "C":
        t_val = time.time()
        vresult = validate(sql, db_path)
        if not vresult.ok:
            # 不重试（run_with_intent 不走 refiner）
            yield StateUpdate(
                kind="error",
                payload=f"Validator rejected SQL: {vresult.error}",
            )
            return
        sql = vresult.sql  # 可能注入 LIMIT
        yield StateUpdate(
            kind="agent_completed",
            agent="Validator",
            payload=AppAgentStep(
                name="Validator",
                duration_ms=int((time.time() - t_val) * 1000),
                status="success",
                summary="✓ 5 项校验通过",
                detail={"sql": sql},
            ),
        )

    # ---- Execute ----
    t_exec = time.time()
    try:
        with duckdb.connect(str(db_path), read_only=True) as con:
            df = con.execute(sql).fetchdf()
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d")
        columns = list(df.columns)
        rows = df.values.tolist()
    except Exception as e:  # noqa: BLE001
        yield StateUpdate(kind="error", payload=f"DuckDB error: {e}")
        return

    exec_ms = int((time.time() - t_exec) * 1000)
    yield StateUpdate(
        kind="agent_completed",
        agent="Executor",
        payload=AppAgentStep(
            name="Executor",
            duration_ms=exec_ms,
            status="success",
            summary=f"{len(rows)} 行",
            detail={},
        ),
    )

    # ---- Viz Picker ----
    t_viz = time.time()
    try:
        result = pick_viz(columns, rows, nl_query_label, llm=llm, intent=intent)
        if asyncio.iscoroutine(result):
            chart_type, option = await result
        else:
            chart_type, option = result
    except Exception as e:  # noqa: BLE001
        yield StateUpdate(kind="error", payload=f"Viz Picker failed: {e}")
        return

    total_ms = int((time.time() - t_start) * 1000)
    yield StateUpdate(
        kind="agent_completed",
        agent="Viz Picker",
        payload=AppAgentStep(
            name="Viz Picker",
            duration_ms=int((time.time() - t_viz) * 1000),
            status="success",
            summary=f"自动选型 → {chart_type}",
            detail={},
        ),
    )

    # Phase 4k T2: 注入 column_labels / metric_label（单 metric 路径）
    single_col_labels, single_metric_label = _build_column_labels(
        intent, columns, _get_cached_layer()
    )
    yield StateUpdate(
        kind="final_result",
        payload=QueryResult(
            metric=metric_name or "unknown",
            path=compose_path,
            certified=(compose_path == "A"),
            columns=columns,
            rows=rows,
            sql=sql,
            chart_type=chart_type,
            duration_ms=total_ms,
            kpi_bundle=None,
            # T1: 写入 parsed_intent snapshot 供 quick_action_bar 恢复
            parsed_intent=intent.model_dump() if intent else None,
            column_labels=single_col_labels or None,
            metric_label=single_metric_label,
            query=nl_query_label,
        ),
    )
