"""运行时行为的回归测试网（离屏 GUI）。

覆盖 2026-12 审计里的三类「运行时事故」：

* A1 / F7-ui —— 词典页的后台 QThread 还在跑时切主题 / 关窗，进程直接 abort
  （退出码 0xC0000409）。这些用例把当时的复现脚本收进了测试网。
* A7 / H1 —— OCR 安装失败却被当成「安装完成」，用户看到的是假的成功。
* A8 / H2 —— 发音 URL 没做百分号编码，中文词在网络层抛
  ``UnicodeEncodeError``（ValueError，谁都接不住），``#`` 还会被当成
  fragment 的开头把参数吞掉。
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def pump(ms: int = 50) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)


class GuiRegressionBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)


class TestVoiceUrlEncoding(unittest.TestCase):
    """A8 / H2：发音地址必须百分号编码。"""

    def test_chinese_word_is_percent_encoded(self):
        from campus_planner.labkit.wordbook import parser

        url = parser.build_voice_url("你好")
        self.assertIn("%E4%BD%A0%E5%A5%BD", url)
        self.assertNotIn("你好", url)

    def test_hash_becomes_fragment_safe(self):
        from campus_planner.labkit.wordbook import parser

        url = parser.build_voice_url("c#sharp")
        self.assertIn("c%23sharp", url)
        self.assertNotIn("#", url)

    def test_type_parameter_survives_encoding(self):
        from campus_planner.labkit.wordbook import parser

        url = parser.build_voice_url("hello")
        self.assertIn("&type=1", url)

    def test_space_becomes_plus(self):
        from campus_planner.labkit.wordbook import parser

        url = parser.build_voice_url("a b")
        self.assertIn("audio=a+b", url)


class TestClientErrorHandling(unittest.TestCase):
    """A8 / H2：网络层必须接住 UnicodeEncodeError / IncompleteRead。"""

    def test_non_ascii_url_raises_youdao_error_not_value_error(self):
        from campus_planner.labkit.wordbook.client import YoudaoClient, YoudaoError

        client = YoudaoClient(retries=0, min_interval=0)
        with self.assertRaises(YoudaoError):
            client._request("https://example.com/?q=你好", accept="*/*", what="测试")

    def test_incomplete_read_is_wrapped(self):
        import http.client

        from campus_planner.labkit.wordbook.client import YoudaoClient, YoudaoError

        class _Resp:
            status = 200
            headers = {}

            def read(self, *_a, **_k):
                raise http.client.IncompleteRead(b"12")

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

        client = YoudaoClient(retries=0, min_interval=0)
        original = client._open
        client._open = lambda *a, **k: (_ for _ in ()).throw(
            http.client.IncompleteRead(b"12"))
        try:
            with self.assertRaises(YoudaoError):
                client._request("https://example.com/", accept="*/*", what="测试")
        finally:
            client._open = original


class TestOcrHudFailure(unittest.TestCase):
    """A7 / H1：安装失败必须显示为失败，绝不能发「成功」。"""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_failed_install_does_not_emit_succeeded(self):
        from PySide6.QtWidgets import QWidget

        from campus_planner import ocr_download_ui, ocr_env

        original = ocr_env.EnvInstaller.run

        def fake_run(self):
            self.on_error("模拟下载失败：网络错误")
            return False

        ocr_env.EnvInstaller.run = fake_run
        try:
            host = QWidget()
            hud = ocr_download_ui.OcrDownloadHud(host)
            fired: list[str] = []
            hud.succeeded.connect(lambda: fired.append("succeeded"))
            hud.start()
            for _ in range(40):
                pump(50)
                if fired or hud.ball._state in ("error", "done"):
                    break
            self.assertEqual(fired, [], "安装失败却发了 succeeded 信号")
            self.assertEqual(hud.ball._state, "error")
            hud.shutdown()
            host.deleteLater()
        finally:
            ocr_env.EnvInstaller.run = original


class TestThreadLifecycle(unittest.TestCase):
    """A1 / F7-ui：后台线程必须在页面销毁前停干净。"""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_stop_worker_stops_running_thread(self):
        import time

        from campus_planner.labkit.ui.media import stop_worker

        class _Slow:
            """最小的 QThread 替身：真线程 + 可中断。"""

        from PySide6.QtCore import QThread

        class Slow(QThread):
            def run(self):
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if self.isInterruptionRequested():
                        return
                    time.sleep(0.02)

        worker = Slow()
        worker.start()
        self.assertTrue(worker.isRunning())
        self.assertTrue(stop_worker(worker, timeout_ms=2000))
        self.assertFalse(worker.isRunning())

    def test_stop_worker_handles_none(self):
        from campus_planner.labkit.ui.media import stop_worker

        self.assertTrue(stop_worker(None))

    def test_managed_worker_has_no_qt_parent(self):
        """后台线程不能挂在页面 widget 下面：页面一销毁线程就被连带析构。"""
        from campus_planner.labkit.ui.media import _ManagedWorker

        worker = _ManagedWorker()
        self.assertIsNone(worker.parent())

    def test_word_page_stop_clears_all_three_workers(self):
        from campus_planner.labkit.ui.word_page import WordPage

        class _Svc:
            def lookup(self, *a, **k):
                return None

            def suggest(self, *a, **k):
                return []

            def is_saved(self, *_a):
                return False

            def remove(self, *_a):
                return None

            @property
            def client(self):
                return None

        page = WordPage(_Svc())
        for attr in ("_worker", "_save_worker", "_trans_worker"):
            setattr(page, attr, object())
        page.stop()
        self.assertIsNone(page._worker)
        self.assertIsNone(page._save_worker)
        self.assertIsNone(page._trans_worker)

    def test_wordbook_shell_stop_clears_translate_worker(self):
        """旧实现漏掉了 _trans_worker，翻译线程会带着页面一起死。"""
        from campus_planner.pages.wordbook import _WordbookShell

        class _Page:
            def __init__(self):
                self._worker = object()
                self._save_worker = object()
                self._trans_worker = object()
                self.audio = None

        page = _Page()
        _WordbookShell._stop_page(page)
        self.assertIsNone(page._worker)
        self.assertIsNone(page._save_worker)
        self.assertIsNone(page._trans_worker)


if __name__ == "__main__":
    unittest.main()
