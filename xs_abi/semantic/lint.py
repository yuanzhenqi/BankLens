"""Semantic layer lint rules."""
from __future__ import annotations

from dataclasses import dataclass

from xs_abi.semantic.loader import SemanticLayer


@dataclass
class LintError:
    code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


def lint(layer: SemanticLayer) -> list[LintError]:
    errors: list[LintError] = []
    errors.extend(_check_name_uniqueness(layer))           # 新增，放最前
    errors.extend(_check_synonym_uniqueness(layer))
    errors.extend(_check_metric_datasource_refs(layer))
    errors.extend(_check_valid_dimensions_refs(layer))
    errors.extend(_check_dimension_source_refs(layer))
    return errors


def _check_name_uniqueness(layer: SemanticLayer) -> list[LintError]:
    """NAME001: metric 和 dimension 的 name 必须在整个 SemanticLayer 全局唯一."""
    out: list[LintError] = []
    seen_metrics: dict[str, str] = {}   # name -> domain
    seen_dims: dict[str, str] = {}
    for d in layer.domains:
        for m in d.metrics:
            if m.name in seen_metrics:
                out.append(LintError(
                    "NAME001",
                    f"metric 名 '{m.name}' 重复（出现在 domain={seen_metrics[m.name]} 和 domain={d.domain}）",
                ))
            else:
                seen_metrics[m.name] = d.domain
        for dim in d.dimensions:
            if dim.name in seen_dims:
                out.append(LintError(
                    "NAME001",
                    f"dimension 名 '{dim.name}' 重复（出现在 domain={seen_dims[dim.name]} 和 domain={d.domain}）",
                ))
            else:
                seen_dims[dim.name] = d.domain
    return out


def _check_synonym_uniqueness(layer: SemanticLayer) -> list[LintError]:
    owner: dict[str, str] = {}
    out: list[LintError] = []
    for d in layer.domains:
        for m in d.metrics:
            for syn in [m.name, m.label, *m.synonyms]:
                key = syn.lower().strip()
                if key in owner and owner[key] != m.name:
                    out.append(LintError(
                        "SYN001",
                        f"同义词冲突：'{syn}' 同时属于 {owner[key]} 和 {m.name}",
                    ))
                else:
                    owner[key] = m.name
        for dim in d.dimensions:
            for syn in [dim.name, dim.label, *dim.synonyms]:
                key = syn.lower().strip()
                if key in owner and owner[key] != dim.name:
                    out.append(LintError(
                        "SYN001",
                        f"同义词冲突：'{syn}' 同时属于 {owner[key]} 和 {dim.name}",
                    ))
                else:
                    owner[key] = dim.name
    return out


def _check_metric_datasource_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    for d in layer.domains:
        known = {ds.name for ds in d.datasources}
        for m in d.metrics:
            refs = []
            if m.datasource:
                refs.append(m.datasource)
            if m.numerator:
                refs.append(m.numerator.datasource)
            if m.denominator:
                refs.append(m.denominator.datasource)
            for ref in refs:
                if ref not in known:
                    out.append(LintError(
                        "REF001",
                        f"metric {m.name} 引用了未知 datasource: {ref}",
                    ))
    return out


def _check_valid_dimensions_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    # 全局 dim 池（NAME001 已保证每个 dim 名全局唯一）：metric 可跨域引用 dim
    # 例：credit_application.reject_rate 用 asset_quality 域里声明的 product_type
    known = {dim.name for d in layer.domains for dim in d.dimensions}
    for d in layer.domains:
        for m in d.metrics:
            for vd in m.valid_dimensions:
                if vd not in known:
                    out.append(LintError(
                        "REF002",
                        f"metric {m.name} valid_dimensions 引用了未知 dimension: {vd}",
                    ))
    return out


def _check_dimension_source_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    for d in layer.domains:
        ds_fields: dict[str, set[str]] = {
            ds.name: {f.name for f in ds.fields} for ds in d.datasources
        }
        for dim in d.dimensions:
            ds = dim.source.datasource
            if ds not in ds_fields:
                out.append(LintError(
                    "REF003",
                    f"dimension {dim.name} 引用了未知 datasource: {ds}",
                ))
                continue
            # 派生 dim（expression-only）跳过 field 校验；
            # field XOR expression 由 Pydantic model_validator 保证
            if dim.source.expression is not None:
                continue
            if dim.source.field not in ds_fields[ds]:
                out.append(LintError(
                    "REF004",
                    f"dimension {dim.name} 字段 {dim.source.field} 不在 {ds} 中",
                ))
    return out
