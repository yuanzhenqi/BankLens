"""底表库浏览数据 — 合并 dwm view registry + yml datasources block."""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from pathlib import Path

from xs_abi.data.views import load_registry
from xs_abi.semantic.loader import load_directory


@dataclass(frozen=True)
class DataSourceField:
    name: str
    type: str = "string"
    description: str = ""


@dataclass(frozen=True)
class DataSourceTable:
    name: str
    layer: str   # "dwm" / "raw"
    description: str
    grain: str
    fields: list[DataSourceField] = dc_field(default_factory=list)


def get_data_sources(
    views_yml: Path = Path("semantic/views/_registry.yml"),
    models_dir: Path = Path("semantic/models"),
) -> list[DataSourceTable]:
    """返回底表库（dwm + raw）合并清单.

    顺序：dwm 在前（按 _registry.yml 顺序），raw 在后（按 name 字母序）。
    跨域重复的 raw 表（如 dwd_loan_apply）只保留第一次出现。
    """
    out: list[DataSourceTable] = []

    # DWM views
    if views_yml.exists():
        registry = load_registry(views_yml)
        for v in registry:
            base_str = ", ".join(v.base_tables[:3])
            if len(v.base_tables) > 3:
                base_str += f"... 共 {len(v.base_tables)}"
            out.append(DataSourceTable(
                name=v.name,
                layer="dwm",
                description=f"宽表（base: {base_str}）" if v.base_tables else "宽表",
                grain="",  # _registry.yml 没存 grain
                fields=[
                    DataSourceField(name=f.name, type=f.type, description="")
                    for f in v.fields
                ],
            ))

    # Raw tables from yml datasources block
    seen_names = {t.name for t in out}
    raw_tables: dict[str, DataSourceTable] = {}
    layer = load_directory(models_dir)
    for d in layer.domains:
        for ds in d.datasources:
            if ds.name in seen_names or ds.name in raw_tables:
                continue
            raw_tables[ds.name] = DataSourceTable(
                name=ds.name,
                layer="raw",
                description=ds.description or "",
                grain=ds.grain or "",
                fields=[
                    DataSourceField(
                        name=f.name,
                        type=f.type,
                        description=f.description or "",
                    )
                    for f in ds.fields
                ],
            )
    out.extend(sorted(raw_tables.values(), key=lambda t: t.name))
    return out
