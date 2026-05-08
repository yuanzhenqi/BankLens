"""action_buttons 容器骨架测试."""
from xs_abi.app.components.action_buttons import action_buttons


def test_action_buttons_callable():
    """函数能被 import 调用（实际 UI 渲染需 NiceGUI 上下文，这里仅 smoke）."""
    assert callable(action_buttons)
