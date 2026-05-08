"""Dimension synonym 归一化 — planner 输出 age_group → canonical age_bin.

Phase 4n S2 引入。背景：planner.j2 历史上曾写过 `age_group` 这种非 canonical
名称，且 LLM 自由发挥也会输出"按年龄段=age_range"等同义词，导致 executor 校验
对照 valid_dimensions 时失败。

策略（按优先级）:
1. 硬编码 alias（覆盖最常见的几个）
2. semantic layer 的 dimension.synonyms 反查
3. 都查不到 → 保留原样让 executor 报错（不静默吞）
"""
from __future__ import annotations

from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.semantic.loader import SemanticLayer

_HARDCODED_ALIASES: dict[str, str] = {
    "age_group": "age_bin",
    "age_range": "age_bin",
    "score_group": "score_bin",
    "score_range": "score_bin",
    "credit_score_group": "credit_score_bin",
    "credit_score_range": "credit_score_bin",
}


def _build_synonym_index(
    layer: SemanticLayer, valid_set: set[str],
) -> dict[str, str]:
    """收集所有 dimension 的 synonym → canonical name 映射.

    仅保留 canonical 在 valid_set 中的项（避免归一到无效维度）。
    """
    syn_to_name: dict[str, str] = {}
    for d in layer.domains:
        for dim in d.dimensions:
            if dim.name not in valid_set:
                continue
            for s in dim.synonyms:
                key = s.lower().strip()
                if key and key not in syn_to_name:
                    syn_to_name[key] = dim.name
    return syn_to_name


def normalize_dimensions(
    intent: ParsedIntent,
    linked_metrics: list[LinkedMetric],
    layer: SemanticLayer | None,
) -> ParsedIntent:
    """把 intent.dimensions 中非 canonical 的名字映射到 canonical name.

    layer 为 None 时仅做硬编码 alias 转换。
    无法识别的 dimension 保留原样（executor 会报"不支持按 X 拆分"）。
    """
    if not intent.dimensions:
        return intent

    valid_set: set[str] = set()
    if layer is not None:
        for lm in linked_metrics:
            m = layer.get_metric(lm.name)
            if m:
                valid_set.update(m.valid_dimensions)
        syn_index = _build_synonym_index(layer, valid_set)
    else:
        syn_index = {}

    new_dims: list[str] = []
    for d in intent.dimensions:
        if d in valid_set:
            new_dims.append(d)
            continue
        alias = _HARDCODED_ALIASES.get(d)
        if alias and (not valid_set or alias in valid_set):
            new_dims.append(alias)
            continue
        canonical = syn_index.get(d.lower().strip())
        if canonical:
            new_dims.append(canonical)
            continue
        new_dims.append(d)

    intent.dimensions = new_dims
    return intent
