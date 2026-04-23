"""Semantic layer YAML loader."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from xs_abi.semantic.models import Domain, Metric, Dimension


class SemanticLayer(BaseModel):
    domains: list[Domain]

    def get_metric(self, name: str) -> Metric | None:
        for d in self.domains:
            for m in d.metrics:
                if m.name == name:
                    return m
        return None

    def get_dimension(self, name: str) -> Dimension | None:
        for d in self.domains:
            for dim in d.dimensions:
                if dim.name == name:
                    return dim
        return None

    def all_metric_names(self) -> list[str]:
        return [m.name for d in self.domains for m in d.metrics]

    def all_synonyms(self) -> dict[str, list[str]]:
        """返回 {metric_or_dim_name: synonyms...}，供 lint 查全局唯一性."""
        out: dict[str, list[str]] = {}
        for d in self.domains:
            for m in d.metrics:
                out[m.name] = list(m.synonyms)
            for dim in d.dimensions:
                out[dim.name] = list(dim.synonyms)
        return out


def _load_one(path: Path) -> Domain:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Domain.model_validate(raw)


def load_directory(path: Path) -> SemanticLayer:
    """加载单个 YAML 文件或整个目录下所有 .yml 文件."""
    if path.is_file():
        return SemanticLayer(domains=[_load_one(path)])
    files = sorted(path.glob("*.yml")) + sorted(path.glob("*.yaml"))
    return SemanticLayer(domains=[_load_one(f) for f in files])
