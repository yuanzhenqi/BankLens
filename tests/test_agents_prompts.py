"""Jinja2 prompt 加载器."""
from __future__ import annotations

import pytest

from xs_abi.agents.prompts import render_prompt


def test_render_planner_prompt():
    rendered = render_prompt("planner", user_query="今年三月不良率")
    assert "今年三月不良率" in rendered
    assert "JSON" in rendered.upper() or "json" in rendered


def test_render_unknown_prompt_raises():
    with pytest.raises(FileNotFoundError):
        render_prompt("nonexistent", x=1)


def test_render_with_dict_var():
    # entity_linker 用 candidates_json 这种结构化变量
    rendered = render_prompt(
        "entity_linker",
        user_term="M3+",
        candidates_json='[{"name":"overdue_rate_m3"}]',
    )
    assert "M3+" in rendered
    assert "overdue_rate_m3" in rendered
