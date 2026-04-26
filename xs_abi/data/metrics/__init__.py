"""Phase 4a: per-metric SQL composer 子包.

每个 metric 一个模块，导出 compose(intent: ParsedIntent) -> str.
共享 _builder 提供 MetricSpec + build_sql 拼装逻辑.
"""
