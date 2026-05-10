"""全局应用状态. NiceGUI 的 binding 层会订阅这些字段以反应式刷新 UI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from xs_abi.app.api import AgentStep, QueryResult


_HISTORY_MAX = 5


@dataclass
class AppState:
    current_query: str = ""
    history: list[str] = field(default_factory=list)
    agent_steps: list[AgentStep] = field(default_factory=list)
    is_loading: bool = False
    expanded_step: Optional[str] = None  # 当前展开的 agent step name
    error_message: Optional[str] = None  # Phase 4b: 失败原因（None=无失败）

    # Phase 4j T4: feed 流 — 多卡列表（替换原 result 单值字段）
    results: list[QueryResult] = field(default_factory=list)

    show_data_labels: bool = False        # Phase 4k T4: chart 数据标签 toggle 状态
    facet_mode: bool = False              # Phase 4o S5: 按 dim 拆 small multiples
    facet_dim: str = ""                   # 拆开的 dim 列名（默认 col[1]）

    # Phase 4h M4: Quick Action + multi-turn
    semantic_layer: Any = None           # SemanticLayer 实例（main.py 启动时注入）
    parsed_intent: Any = None            # 当前 ParsedIntent（用于 quick action 派生）
    on_quick_action: Any = None          # 异步回调 (intent, label) -> None
    trigger_query_with_context: Any = None  # 异步回调 (new_query: str) -> None（长尾兜底）
    refresh: Any = None                  # 异步回调 () -> None（让 UI 主动重渲染）

    @property
    def result(self) -> Optional[QueryResult]:
        """向后兼容：返回最新 result（latest in feed）.

        现有代码（sidebar_left/right、result_view 旧路径等）读 state.result 不破。
        """
        return self.results[-1] if self.results else None

    def reset_and_start(self, query: str) -> None:
        """新会话 — 清空 feed + 重置 trace + intent."""
        self.results.clear()
        self.parsed_intent = None
        self.agent_steps.clear()
        self.start_query(query)

    def append_to_feed(self, query: str) -> None:
        """继续问 — 保留 feed，追加新一轮."""
        self.start_query(query)

    def start_query(self, query: str) -> None:
        self.current_query = query
        self.agent_steps = []
        self.is_loading = True
        self.expanded_step = None
        self.error_message = None  # 新查询清空上次错误

    def append_agent_step(self, step: AgentStep) -> None:
        # 同名步骤覆盖（避免 started + completed 重复）
        for i, existing in enumerate(self.agent_steps):
            if existing.name == step.name:
                self.agent_steps[i] = step
                return
        self.agent_steps.append(step)

    def finish_query(self, result: QueryResult) -> None:
        """Phase 4j T4: append to feed（不再覆盖）.

        Phase 4o fix: 同步最新 parsed_intent 让多轮追问正确累积 metric。
        之前 state.parsed_intent 只在 _run_quick_action / 首次 hydrate 时更新，
        导致第 N 轮追问拿到第 1 轮的 intent 而不是第 N-1 轮的。
        """
        self.results.append(result)
        self.is_loading = False
        if self.current_query and self.current_query not in self.history:
            self.history.append(self.current_query)
            self.history = self.history[-_HISTORY_MAX:]
        self._sync_parsed_intent_from_result(result)

    def replace_latest_result(self, result: QueryResult) -> None:
        """控件 refine — 替换最新 result，不增 feed 长度."""
        if self.results:
            self.results[-1] = result
        else:
            self.results.append(result)
        self.is_loading = False
        self.error_message = None
        self._sync_parsed_intent_from_result(result)

    def _sync_parsed_intent_from_result(self, result: QueryResult) -> None:
        """Phase 4o fix: 把 result.parsed_intent (dict snapshot) 反序列化回 ParsedIntent."""
        raw = getattr(result, "parsed_intent", None)
        if not raw:
            return
        try:
            from xs_abi.agents.state import ParsedIntent
            if isinstance(raw, dict):
                self.parsed_intent = ParsedIntent(**raw)
            else:
                self.parsed_intent = raw
        except Exception:  # noqa: BLE001
            pass

    def fail_query(self, error: str) -> None:
        self.is_loading = False
        self.error_message = error
