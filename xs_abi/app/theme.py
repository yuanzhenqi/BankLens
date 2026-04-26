"""调色板 + 字体 + 密度参数. 见前端 spec §7."""
from __future__ import annotations

COLORS: dict[str, str] = {
    "bg": "#ffffff",
    "bg_alt": "#fafafa",
    "border": "#e5e7eb",
    "text": "#111827",
    "text_dim": "#6b7280",
    "text_dim2": "#9ca3af",
    "primary": "#2563eb",
    "primary_bg": "#eff6ff",
    "success": "#10b981",
    "success_bg": "#ecfdf5",
    "warning": "#f59e0b",
    "warning_bg": "#fffbeb",
    "error": "#ef4444",
    "error_bg": "#fef2f2",
    "code_bg": "#1e293b",
    "code_text": "#e2e8f0",
    "danger": "#dc2626",   # NEW Phase 4b: tailwind red-600 — failure card 用
}

FONTS: dict[str, str] = {
    "sans": '-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", '
            '"Microsoft YaHei", sans-serif',
    "mono": '"JetBrains Mono", Menlo, Monaco, "Courier New", monospace',
    "digits": 'font-feature-settings: "tnum";',
}

density: dict[str, int] = {
    "row_height": 28,
    "sidebar_left": 240,
    "sidebar_right": 320,
}
