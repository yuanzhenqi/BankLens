from __future__ import annotations

from xs_abi.app.theme import COLORS, FONTS, density


def test_colors_has_required_keys():
    required = {
        "bg", "bg_alt", "border", "text", "text_dim", "text_dim2",
        "primary", "success", "success_bg", "warning", "warning_bg",
        "error", "error_bg", "code_bg", "code_text",
    }
    assert required.issubset(set(COLORS.keys()))


def test_colors_are_hex_strings():
    for key, val in COLORS.items():
        assert isinstance(val, str), f"{key} 不是字符串"
        assert val.startswith("#"), f"{key} 不是 hex"


def test_fonts_has_mono_and_sans():
    assert "sans" in FONTS
    assert "mono" in FONTS
    assert "tnum" in FONTS["digits"]  # tabular-nums for numbers


def test_density_compact():
    assert density["row_height"] == 28
    assert density["sidebar_left"] == 240
    assert density["sidebar_right"] == 320
