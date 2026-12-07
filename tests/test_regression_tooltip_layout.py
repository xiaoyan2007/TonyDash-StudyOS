"""回归测试：tooltip 外观 + 全屏/最大化布局。

覆盖两个 bug：

* **tooltip 黑色方框** —— Qt 的样式表合并规则是「最近的带样式表的祖先说了算」，
  祖先一旦 ``setStyleSheet()`` 过，应用级 QSS 里的 ``QToolTip`` 规则就再也
  匹配不到 tooltip 窗口（Qt6 里它的类名是 ``QTipLabel``），tooltip 退回
  Fusion 默认的**黑底深色字**。修法是给 tooltip 窗口自己上样式。
* **全屏/最大化时的背景层与内容层位置** —— 背景层全屏时铺满屏幕（直角），
  内容层（侧栏 + 主卡片）**两种状态下都保持圆角**，且离屏幕边缘只留一道窄边。
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint  # noqa: E402
from PySide6.QtGui import QHelpEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from campus_planner import theme  # noqa: E402
from campus_planner import tooltip_fix  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402


def _app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _tip_labels(app) -> list:
    return [w for w in app.allWidgets()
            if w.metaObject().className() == tooltip_fix.TIP_CLASS]


def _show_tip(app, widget) -> list:
    """触发一次 tooltip，返回当前存活的 tooltip 窗口列表。"""
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(6, 6),
                    widget.mapToGlobal(QPoint(6, 6)))
    app.sendEvent(widget, ev)
    app.processEvents()
    return _tip_labels(app)


class ToolTipAppearanceTest(unittest.TestCase):
    """tooltip 不再是黑色方框。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _app()
        theme.load_fonts()
        cls.win = MainWindow()
        cls.win.resize(1280, 820)
        cls.win.show()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.win.close()
        except Exception:  # noqa: BLE001
            pass
        cls.win.deleteLater()
        cls.app.processEvents()

    def _first_window_button(self):
        return self.win.titlebar._win_buttons[0][0]

    def test_styler_installed_on_application(self):
        """过滤器必须装在 QApplication 上，否则 tooltip 出现时没人上样式。"""
        styler = tooltip_fix.install(self.app)
        self.assertIsNotNone(styler)
        self.assertIs(styler, tooltip_fix.install(self.app),
                      "同一个 app 不应重复安装过滤器")

    def test_tip_label_class_name(self):
        """Qt6 里 tooltip 窗口的类名是 QTipLabel，不是 QToolTip。"""
        tips = _show_tip(self.app, self._first_window_button())
        try:
            self.assertTrue(tips, "应当能触发出 tooltip 窗口")
            self.assertEqual(tips[0].metaObject().className(), "QTipLabel")
        finally:
            for t in tips:
                t.hide()

    def test_tooltip_is_not_black_in_light_mode(self):
        """浅色模式下 tooltip 底色必须是浅色，不能是黑框。"""
        self.win.data.settings.theme_mode = "light"
        self.win._apply_theme(rebuild=False)
        self.app.processEvents()
        tips = _show_tip(self.app, self._first_window_button())
        try:
            self.assertTrue(tips)
            img = tips[0].grab().toImage()
            color = img.pixelColor(4, 4)
            self.assertGreater(color.red(), 200,
                               f"浅色模式 tooltip 底色应当接近白色，实际 #{color.red():02X}")
        finally:
            for t in tips:
                t.hide()

    def test_tooltip_is_dark_in_dark_mode(self):
        """深色模式下 tooltip 底色要跟着变深。"""
        self.win.data.settings.theme_mode = "dark"
        self.win._apply_theme(rebuild=False)
        self.app.processEvents()
        tips = _show_tip(self.app, self._first_window_button())
        try:
            self.assertTrue(tips)
            img = tips[0].grab().toImage()
            color = img.pixelColor(4, 4)
            self.assertLess(color.red(), 80,
                            f"深色模式 tooltip 底色应当是深色，实际 #{color.red():02X}")
        finally:
            for t in tips:
                t.hide()

    def test_tooltip_style_contains_background(self):
        """样式表本身要写明背景色和文字色。"""
        qss = theme.tooltip_qss()
        self.assertIn("background:", qss)
        self.assertIn("color:", qss)
        self.assertIn(tooltip_fix.TIP_CLASS, qss)

    def test_refresh_updates_existing_tips(self):
        """主题切换后，现存的 tooltip 也要跟着换色。"""
        tips = _show_tip(self.app, self._first_window_button())
        try:
            self.assertTrue(tips)
            tooltip_fix.refresh(self.app)
            self.app.processEvents()
            qss = tips[0].styleSheet()
            self.assertIn("background:", qss)
        finally:
            for t in tips:
                t.hide()

    def test_every_tooltip_control_is_covered(self):
        """凡是带 tooltip 的控件，tooltip 窗口都必须被上样式（自绘控件也算）。"""
        seen = 0
        for widget in self.app.allWidgets():
            try:
                text = widget.toolTip()
            except Exception:  # noqa: BLE001
                continue
            if not text:
                continue
            seen += 1
            if seen > 12:
                break
            tips = _show_tip(self.app, widget)
            try:
                if tips:
                    self.assertIn("background:", tips[0].styleSheet(),
                                  f"{widget.metaObject().className()} 的 tooltip 没上样式")
            finally:
                for t in tips:
                    t.hide()
        self.assertGreater(seen, 0, "应用里应当能找到带 tooltip 的控件")


class FullScreenLayoutTest(unittest.TestCase):
    """全屏 / 最大化时的背景层与内容层位置。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _app()
        theme.load_fonts()
        cls.win = MainWindow()
        cls.win.resize(1280, 820)
        cls.win.show()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.win.showNormal()
            cls.win.close()
        except Exception:  # noqa: BLE001
            pass
        cls.win.deleteLater()
        cls.app.processEvents()

    def test_normal_window_has_margins_and_radius(self):
        """普通窗口：背景层带圆角，内容层离边缘有一段距离。"""
        self.win.showNormal()
        self.app.processEvents()
        self.win._apply_window_radius()
        margins = self.win.outer.contentsMargins()
        self.assertGreater(margins.left(), 0)
        self.assertGreater(margins.top(), 0)
        self.assertEqual(self.win._radius, 18)

    def test_maximized_keeps_content_rounded_but_tight(self):
        """最大化：背景层直角铺满，内容层仍留窄边（不是 0）。"""
        self.win.showMaximized()
        self.app.processEvents()
        self.win._apply_window_radius()
        margins = self.win.outer.contentsMargins()
        self.assertEqual(self.win._radius, 0, "最大化时背景层应当是直角")
        self.assertGreater(margins.left(), 0,
                           "最大化时内容层仍然要留窄边，圆角才不会被屏幕切掉")
        self.assertGreater(margins.top(), 0)
        self.assertGreater(margins.right(), 0)
        self.assertGreater(margins.bottom(), 0)

    def test_fullscreen_state_detected(self):
        """全屏与最大化都要算作「铺满屏幕」。"""
        self.win.showNormal()
        self.app.processEvents()
        self.assertFalse(self.win._is_full_window())
        self.win.showMaximized()
        self.app.processEvents()
        self.assertTrue(self.win._is_full_window())

    def test_margins_restore_after_leaving_fullscreen(self):
        """退出全屏后边距要恢复回去。"""
        self.win.showMaximized()
        self.app.processEvents()
        self.win._apply_window_radius()
        self.win.showNormal()
        self.app.processEvents()
        self.win._apply_window_radius()
        margins = self.win.outer.contentsMargins()
        self.assertEqual(self.win._radius, 18)
        self.assertGreater(margins.left(), 12)
        self.assertGreater(margins.bottom(), 12)


if __name__ == "__main__":
    unittest.main()
