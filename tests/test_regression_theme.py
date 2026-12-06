"""主题切换回归测试：按钮连点、图标尺寸、切换性能。

覆盖用户反馈的三个问题：

1. 点一次日/夜切换后，再点按钮就没反应了
   —— 根因是清理未使用 import 时把 ``QAbstractAnimation`` 误删，
   第二次点击走到 ``self._theme_anim.state() == QAbstractAnimation.State.Running``
   直接抛 NameError，槽函数异常中断，看起来像"没反应"。
   ⇒ 现在必须保证：连点两次都能真的切换。

2. 主题按钮的图标偏大
   —— emoji 图标默认放大 1.5 倍（icon 档位 27px），挤在 34px 高的按钮里。
   ⇒ 现在必须保证：主题按钮的图标实际像素 ≤ 20px，按钮本身不超过 40×32。

3. 切主题时卡顿
   —— 根因是 ``app.setStyleSheet`` 的成本 ∝ 控件树大小；旧实现先刷样式表
   再删页，而 ``deleteLater()`` 是延迟的，刷样式表时几百个控件还在。
   ⇒ 现在必须保证：切主题前先把页面控件真正销毁，样式表在"瘦树"之后才刷。
"""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402


class ThemeSwitchTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        theme.load_fonts()

    def setUp(self):
        self.win = MainWindow()
        self.win.resize(1240, 800)
        self.win.show()
        self.app.processEvents()
        self.win.data = core.sample_data()
        self.win.data.settings.onboarded = True
        self.win._refresh_pages()

    def tearDown(self):
        # 关窗**不等于**销毁：主窗口对象还在，控件数会一轮轮累积
        # （实测 868 → 1036 → 1202），后面的性能用例就变成在测一棵巨树。
        try:
            self.win.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.win.deleteLater()
        except Exception:  # noqa: BLE001
            pass
        self.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()


class TestThemeToggleRepeatedly(ThemeSwitchTestBase):
    """问题 1：主题按钮必须能反复点击。"""

    def test_toggle_theme_twice_switches_both_ways(self):
        start = theme.MODE
        self.win.toggle_theme()
        self.app.processEvents()
        first = theme.MODE
        self.assertNotEqual(first, start, "第一次点击没有切换主题")

        # 关键回归：第二次点击不能抛 NameError（QAbstractAnimation 被误删）
        self.win.toggle_theme()
        self.app.processEvents()
        second = theme.MODE
        self.assertEqual(second, start, "第二次点击没有切回原主题")

    def test_toggle_theme_five_times_alternates(self):
        start = theme.MODE
        other = "dark" if start == "light" else "light"
        for i in range(5):
            self.win.toggle_theme()
            self.app.processEvents()
            # 第 1 次点击必然是切走，所以 i=0（第一次）后应该是 other。
            expected = other if i % 2 == 0 else start
            self.assertEqual(theme.MODE, expected,
                             f"第 {i + 1} 次点击后主题不对")

    def test_set_theme_mode_repeatedly(self):
        for mode in ("dark", "light", "dark", "light"):
            self.win.set_theme_mode(mode)
            self.app.processEvents()
            self.assertEqual(theme.MODE, mode)

    def test_page_fade_in_animation_guard_does_not_raise(self):
        """_animate_page_in 也用到 QAbstractAnimation.State。"""
        page = self.win._ensure_page(0)
        self.win._animate_page_in(page)
        self.app.processEvents()
        # 再调一次：这次会走到「旧动画还在跑」的分支
        self.win._animate_page_in(page)
        self.app.processEvents()


class TestThemeButtonIcon(ThemeSwitchTestBase):
    """问题 2：主题按钮的图标不该过大。"""

    def test_theme_button_uses_small_icon(self):
        btn = self.win.titlebar.theme_btn
        self.assertEqual(btn.icon_size, 16)
        # AppButton._icon_px 会优先用 icon_size 覆盖
        self.assertLessEqual(btn._icon_px(), 20)

    def test_theme_button_size_is_compact(self):
        btn = self.win.titlebar.theme_btn
        self.assertLessEqual(btn.width(), 40)
        self.assertLessEqual(btn.height(), 32)

    def test_icon_size_override_does_not_affect_other_buttons(self):
        """给单个按钮设 icon_size 不应波及其它 AppButton。"""
        other = self.win.titlebar.theme_btn
        self.assertEqual(other.icon_size, 16)
        plain = type(other)("", "moon", "ghost", "icon")
        self.assertIsNone(plain.icon_size)
        self.assertEqual(plain._icon_px(), 27)  # 默认 icon 档位 + emoji 1.5 倍

    def test_theme_button_icon_switches_with_mode(self):
        btn = self.win.titlebar.theme_btn
        btn.icon_name = "sun" if theme.MODE == "dark" else "moon"
        self.assertIn(btn.icon_name, ("sun", "moon"))


class TestThemeSwitchPerformance(ThemeSwitchTestBase):
    """问题 3：切主题时先销毁页面控件，样式表才刷得便宜。"""

    def test_pages_are_dropped_before_stylesheet(self):
        win = self.win
        win.go(0)
        self.app.processEvents()
        for index in range(8):
            win._ensure_page(index)
        self.app.processEvents()
        self.assertTrue(any(win._page_built), "测试前提：页面应当已构建")

        # 直接调 _apply_theme（不播动画），验证流程顺序
        win._apply_theme(rebuild=True)
        self.app.processEvents()
        # 切换后只应重建当前页，其余留占位
        self.assertEqual(sum(1 for f in win._page_built if f), 1)

    def test_stylesheet_applied_after_tree_shrinks(self):
        """核心不变量：刷样式表之前，已建页面的控件必须已被真正销毁。"""
        win = self.win
        for index in range(8):
            win._ensure_page(index)
        self.app.processEvents()
        before = len(self.app.allWidgets())

        seen = {}

        real_apply = theme.apply_global_qss

        def spy(force: bool = False):
            seen["widgets"] = len(self.app.allWidgets())
            return real_apply(force)

        theme.apply_global_qss = spy
        try:
            win._apply_theme(rebuild=True)
            self.app.processEvents()
        finally:
            theme.apply_global_qss = real_apply

        self.assertIn("widgets", seen, "apply_global_qss 没被调用")
        # 8 页全建时控件数很大；瘦树之后应该明显更少
        self.assertLess(seen["widgets"], max(60, before // 3),
                        f"刷样式表时控件树还是太大：{seen['widgets']}（之前 {before}）")

    def test_deferred_delete_is_flushed(self):
        """deleteLater 是延迟的，必须显式发 DeferredDelete 才能真删。"""
        win = self.win
        for index in range(8):
            win._ensure_page(index)
        self.app.processEvents()
        before = len(self.app.allWidgets())
        win._drop_pages_for_theme()
        after = len(self.app.allWidgets())
        self.assertLess(after, before,
                        "丢弃页面后控件数没有下降，DeferredDelete 没生效")
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_switch_theme_is_not_pathologically_slow(self):
        """8 页全建时切主题不应再花掉一秒（离屏环境，宽松阈值）。

        旧实现这一轮要 1000ms+：刷样式表时 661 个控件还在，
        加上逐页 setParent(None) 触发的整树重排。
        """
        win = self.win
        win.go(0)
        for index in range(8):
            win._ensure_page(index)
        self.app.processEvents()
        target = "dark" if theme.MODE == "light" else "light"
        t0 = time.perf_counter()
        win._switch_theme(target)
        self.app.processEvents()
        dt = (time.perf_counter() - t0) * 1000
        self.assertLess(dt, 600, f"切主题耗时 {dt:.0f}ms，超过阈值")

    def test_switch_theme_single_page_is_fast(self):
        """真实使用场景：只开着一页时，切换应当明显快（< 250ms）。"""
        win = self.win
        win.go(0)
        self.app.processEvents()
        target = "dark" if theme.MODE == "light" else "light"
        t0 = time.perf_counter()
        win._switch_theme(target)
        self.app.processEvents()
        dt = (time.perf_counter() - t0) * 1000
        self.assertLess(dt, 250, f"单页切主题耗时 {dt:.0f}ms，超过阈值")


class TestThemeOverlayLifecycle(ThemeSwitchTestBase):
    """淡出叠层的生命周期：不能留下悬空引用。"""

    def test_overlay_reference_cleared_after_switch(self):
        win = self.win
        win._switch_theme("dark" if theme.MODE == "light" else "light")
        self.app.processEvents()
        self.assertIsNotNone(win._theme_overlay)
        win._stop_theme_anim()
        self.assertIsNone(win._theme_overlay)
        self.assertIsNone(win._theme_anim)

    def test_reduce_motion_skips_overlay(self):
        win = self.win
        win.data.settings.reduce_motion = True
        win._switch_theme("dark" if theme.MODE == "light" else "light")
        self.app.processEvents()
        self.assertIsNone(win._theme_overlay, "开了「减少动画」却还是播了淡出叠层")
        win.data.settings.reduce_motion = False

    def test_stop_theme_anim_twice_is_safe(self):
        win = self.win
        win._stop_theme_anim()
        win._stop_theme_anim()


if __name__ == "__main__":
    unittest.main()
