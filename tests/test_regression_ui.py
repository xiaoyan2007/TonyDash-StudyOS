"""回归测试：主程序界面层（main.py / pages/*.py / widgets.py）。

这里守的是 B 阶段修掉的四条界面 bug：

* **F1-ui 主页清单不落盘**：勾掉「开始使用」清单只改了内存里的
  ``settings.checklist_dismissed``，从没写进 data.json。关掉软件再打开，
  清单又冒出来 —— 用户会以为自己的勾选丢了。
* **F2/F3-ui 保存失败被吞**：写盘失败时只弹一次 toast，状态栏照样显示
  「● 数据已保存在本机」，用户以为存上了；关窗时的最后一次保存更是
  ``except OSError: pass``，静默丢掉全部改动。
* **F10-ui 考试卡片状态不刷新**：状态从「待考」翻成「进行中/已结束」时，
  页面只发了个信号给侧栏，卡片上的状态标签还是旧的。
* **F11-ui hero 倒计时卡住**：``_next`` 只在 set_data 里算一次，一场考试
  结束后 hero 一直盯着那场已结束的考试，下一场永远不显示。
* **F8-ui Toast 悬空**：resize 时直接摸 ``self._toast._toast``，可上一条
  提示早被 deleteLater 了，调用悬空指针会 RuntimeError，拖窗口直接崩。

只要有人把「状态翻转不重渲染」「保存失败不提示」「清单不落盘」改回去，
这里的用例就会红。
"""
from __future__ import annotations

import os
import unittest
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from campus_planner import core, widgets
from campus_planner.pages import exams, home

_APP = QApplication.instance() or QApplication([])


class _MainWindowMixin:
    """造一个不真的显示的主窗口（save_data / toast 都打桩）。"""

    def make_window(self):
        from campus_planner import main as main_mod

        win = main_mod.MainWindow.__new__(main_mod.MainWindow)
        # 只装 closeEvent / _save_now / _render_status 用到的东西
        from PySide6.QtCore import QTimer

        win._save_timer = QTimer()
        win._save_timer.setSingleShot(True)
        win._save_failed = False
        win._save_error = ""
        win.toasts = []
        win.toast = lambda text, kind="ok", *a, **k: win.toasts.append((text, kind))
        win._save_now = lambda: main_mod.MainWindow._save_now(win)
        win._render_status = lambda: main_mod.MainWindow._render_status(win)
        return win


class TestSaveFailureIsLoud(_MainWindowMixin, unittest.TestCase):
    """F2/F3-ui：写盘失败必须报错，不能假装成功。"""

    def test_save_failure_sets_flag_and_toasts(self):
        import campus_planner.main as main_mod

        win = self.make_window()
        win.data = core.AppData()
        status = {"text": ""}

        def fake_render():
            status["text"] = win.status_label.text() if hasattr(win, "status_label") else ""

        # 给一个假的 status_label
        class _Label:
            def __init__(self):
                self._t = ""

            def setText(self, t):
                self._t = t

            def text(self):
                return self._t

        win.status_label = _Label()
        win._render_status = lambda: main_mod.MainWindow._render_status(win)

        def boom(data, path=None):
            raise OSError("磁盘已满")

        orig = core.save_data
        core.save_data = boom
        try:
            ok = win._save_now()
        finally:
            core.save_data = orig

        self.assertFalse(ok, "保存失败时 _save_now 必须返回 False")
        self.assertTrue(win._save_failed)
        self.assertTrue(any("保存失败" in t for t, _ in win.toasts),
                        "保存失败必须弹提示")
        self.assertIn("保存失败", win.status_label.text())

    def test_save_success_clears_flag(self):
        import campus_planner.main as main_mod

        win = self.make_window()
        win.data = core.AppData()

        class _Label:
            def __init__(self):
                self._t = ""

            def setText(self, t):
                self._t = t

            def text(self):
                return self._t

        win.status_label = _Label()
        win._render_status = lambda: main_mod.MainWindow._render_status(win)
        win._save_failed = True

        ok = win._save_now()
        self.assertTrue(ok)
        self.assertFalse(win._save_failed)


class TestHomeChecklistPersists(unittest.TestCase):
    """F1-ui：主页勾掉的清单必须发出落盘请求。"""

    def test_dismiss_emits_changed(self):
        page = home.HomePage()
        data = core.AppData()
        page.set_data(data)
        fired = []
        page.changed.connect(lambda: fired.append(True))
        page._dismiss_checklist()
        self.assertTrue(data.settings.checklist_dismissed)
        self.assertTrue(fired, "勾掉清单必须发 changed 信号让主程序落盘")


class TestExamStatusRefresh(unittest.TestCase):
    """F10-ui / F11-ui：状态翻转要重渲染，并且要重算下一场考试。"""

    def _page_with(self):
        now = datetime.now()
        done = core.Exam("e1", "已经结束的高数",
                         date=(now - timedelta(hours=3)).date().isoformat(),
                         start_time="08:00", duration=60)
        nxt = core.Exam("e2", "下一场英语",
                        date=(now + timedelta(days=2)).date().isoformat(),
                        start_time="09:00", duration=120)
        data = core.AppData()
        data.exams = [done, nxt]
        page = exams.ExamPage()
        page.set_data(data)
        return page, done, nxt

    def test_next_is_recomputed_on_status_flip(self):
        page, done, nxt = self._page_with()
        self.assertIs(page._next, nxt)
        # 模拟「刚刚那场结束」：页面还盯着已结束的考试
        page._next = done
        page._last_status = "live"
        page._tick()
        self.assertIs(page._next, nxt, "状态翻转后必须重算下一场考试")

    def test_list_is_rerendered_on_status_flip(self):
        page, done, nxt = self._page_with()
        calls = []
        orig = page._render_list
        page._render_list = lambda: (calls.append(1), orig())[1]
        page._next = done
        page._last_status = "live"
        page._tick()
        self.assertTrue(calls, "状态翻转后必须重渲染卡片（F10-ui）")

    def test_hero_is_updated_on_status_flip(self):
        page, done, nxt = self._page_with()
        calls = []
        orig = page._update_hero
        page._update_hero = lambda: (calls.append(1), orig())[1]
        page._next = done
        page._last_status = "live"
        page._tick()
        self.assertTrue(calls, "状态翻转后必须刷新 hero（F11-ui）")

    def test_no_infinite_recursion(self):
        """_update_hero 末尾会调 _tick，不能无限递归。"""
        page, _done, _nxt = self._page_with()
        page._tick()
        page._tick()


class TestToastNoDanglingAccess(unittest.TestCase):
    """F8-ui：Toast 被销毁后不能再被访问。"""

    def test_hide_current_is_safe_when_toast_gone(self):
        host = widgets.ToastHost(None)
        # 模拟一个已经被 deleteLater 的 toast
        class _Dead:
            def hide_animated(self):
                raise RuntimeError("wrapped C/C++ object of type Toast has been deleted")

        host._toast = _Dead()
        host.hide_current()  # 不该抛异常

    def test_hide_current_without_toast(self):
        host = widgets.ToastHost(None)
        host.hide_current()  # 不该抛异常

    def test_show_message_forgets_destroyed_toast(self):
        parent = widgets.QWidget()
        host = widgets.ToastHost(parent)
        parent.resize(400, 300)
        host.show_message("第一条", "ok")
        first = host._toast
        self.assertIsNotNone(first)
        host.show_message("第二条", "ok")
        self.assertIsNot(host._toast, first)


if __name__ == "__main__":
    unittest.main()
