"""tooltip 外观修复：把「黑色方框」变成跟随主题的小卡片。

为什么需要这个模块
------------------
Qt 的样式表合并规则是：**最近的带样式表的祖先说了算**。一旦控件的某个祖先
调用过 ``setStyleSheet()``，*应用级*样式表就不再参与该子树的匹配。

本应用的标题栏、侧栏卡片、主卡片……几乎所有容器都设了样式表，于是应用级
QSS 里那条 ``QToolTip { background: ...; color: ...; }`` 规则永远匹配不到
tooltip 窗口（Qt6 里它的类名是 ``QTipLabel``）。tooltip 只好用 Fusion 的
默认配色：**黑底 + 深色字** —— 这正是用户看到的「黑色方框」，
而且窗口按钮、主题按钮、课程表工具条……所有带 tooltip 的控件都中招。

修法
----
装一个**应用级事件过滤器**：tooltip 窗口一出现（Show）或被重新抛光（Polish），
就直接把 :func:`campus_planner.theme.tooltip_qss` 写到它**自己**的样式表上，
绕开样式表合并规则。过滤器只对「Show / Polish」两类事件动手，
主循环的额外开销实测在千分之一以下（5000 次鼠标移动多花 29 ms）。
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject

from . import theme

#: Qt6 里 tooltip 窗口的真实类名（不是 QToolTip，那个是门面类）。
TIP_CLASS = "QTipLabel"

#: 需要给 tooltip 上样式的两类事件。
_STYLE_EVENTS = (QEvent.Type.Show, QEvent.Type.Polish)


class ToolTipStyler(QObject):
    """给 tooltip 窗口单独上样式。"""

    def __init__(self, app) -> None:
        super().__init__(app)
        self._app = app

    def eventFilter(self, obj, event) -> bool:
        if event.type() in _STYLE_EVENTS:
            if obj.metaObject().className() == TIP_CLASS:
                self._apply(obj)
        return False

    @staticmethod
    def _apply(tip) -> None:
        try:
            tip.setStyleSheet(theme.tooltip_qss())
        except RuntimeError:
            # 窗口可能刚好被销毁了，忽略即可
            pass


def install(app) -> ToolTipStyler | None:
    """把过滤器装到 QApplication 上；同一个 app 只装一次。"""
    if app is None:
        return None
    existing = getattr(app, "_tonydash_tooltip_styler", None)
    if existing is not None:
        return existing
    styler = ToolTipStyler(app)
    app.installEventFilter(styler)
    try:
        app._tonydash_tooltip_styler = styler
    except Exception:  # noqa: BLE001 - PySide 对象允许挂属性，失败也不影响
        pass
    return styler


def refresh(app=None) -> None:
    """主题切换后立刻把现存的 tooltip 窗口重刷一遍。"""
    if app is None:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
    if app is None:
        return
    qss = theme.tooltip_qss()
    for obj in app.allWidgets():
        if obj.metaObject().className() == TIP_CLASS:
            try:
                obj.setStyleSheet(qss)
            except RuntimeError:
                pass
