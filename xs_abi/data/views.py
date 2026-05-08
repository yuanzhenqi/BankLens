"""DuckDB View loader：读 _registry.yml + .sql 文件，按依赖顺序 CREATE OR REPLACE."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import duckdb
import yaml


@dataclass(frozen=True)
class ViewField:
    name: str
    type: str = "string"


@dataclass(frozen=True)
class ViewMeta:
    name: str
    source: str
    base_tables: list[str] = field(default_factory=list)
    fields: list[ViewField] = field(default_factory=list)


def load_registry(path: Path) -> list[ViewMeta]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    out: list[ViewMeta] = []
    for entry in raw:
        fields_raw = entry.get("fields") or []
        out.append(ViewMeta(
            name=entry["name"],
            source=entry["source"],
            base_tables=list(entry.get("base_tables") or []),
            fields=[ViewField(name=f["name"], type=f.get("type", "string"))
                    for f in fields_raw],
        ))
    return out


def create_dwm_views(
    con: duckdb.DuckDBPyConnection,
    registry: Sequence[ViewMeta],
    views_dir: Path,
) -> None:
    """按 registry 顺序读 .sql + CREATE OR REPLACE VIEW <name> AS <sql>."""
    for v in registry:
        sql_path = views_dir / v.source
        sql = sql_path.read_text(encoding="utf-8").strip().rstrip(";")
        con.execute(f"CREATE OR REPLACE VIEW {v.name} AS {sql}")
