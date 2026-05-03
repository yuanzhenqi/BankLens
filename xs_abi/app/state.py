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
    result: Optional[QueryResult] = None
    is_loading: bool = False
    expanded_step: Optional[str] = None  # 当前展开的 agent step name
    error_message: Optional[str] = None  # Phase 4b: 失败原因（None=无失败）

    # Phase 4h M4: Quick Action + multi-turn
    semantic_layer: Any = None           # SemanticLayer 实例（main.py 启动时注入）
    parsed_intent: Any = None            # 当前 ParsedIntent（用于 quick action 派生）
    on_quick_action: Any = None          # 异步回调 (intent, label) -> None
    trigger_query_with_context: Any = None  # 异步回调 (new_query: str) -> None（长尾兜底）

    def start_query(self, query: str) -> None:
        self.current_query = query
        self.agent_steps = []
        self.result = None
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
        self.result = result
        self.is_loading = False
        if self.current_query and self.current_query not in self.history:
            self.history.append(self.current_query)
            self.history = self.history[-_HISTORY_MAX:]

    def fail_query(self, error: str) -> None:
        self.is_loading = False
        self.error_message = error
