"""面板的只读契约（R07）与「还原失败必须可见」（G9 的一环）。

面板是一段自包含 HTML + JS，没有构建步骤，所以这里做的是静态断言：
页面里不允许出现任何写操作入口，且必须渲染 `restore_errors`。
"""

from __future__ import annotations

from mihomo_pilot.panel import PANEL_HTML


def test_panel_has_no_write_controls():
    lowered = PANEL_HTML.lower()
    assert "<form" not in lowered
    assert 'method="post"' not in lowered
    assert "put" not in lowered.replace("input", "")  # 连 PUT 字样都不该出现
    # 唯一的交互按钮只能是刷新
    assert lowered.count("<button") == 1
    assert "刷新" in PANEL_HTML


def test_panel_surfaces_restore_errors():
    """写失败导致的还原失败，必须在页面上直接可读，而不是只躺在日志里。"""
    assert "restore_errors" in PANEL_HTML
    assert "还原失败" in PANEL_HTML
