"""Jinja2 prompt 模板加载器 — `prompts/<name>.j2` 加载并渲染."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

_TEMPLATE_DIR = Path(__file__).parent / "prompts"
_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    undefined=StrictUndefined,  # 缺变量直接报错，避免静默失败
    autoescape=False,            # prompt 不是 HTML
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_prompt(name: str, **vars: Any) -> str:
    """渲染 `prompts/<name>.j2`；缺变量抛 UndefinedError."""
    path = _TEMPLATE_DIR / f"{name}.j2"
    if not path.exists():
        raise FileNotFoundError(f"prompt template not found: {path}")
    return _env.get_template(f"{name}.j2").render(**vars)
