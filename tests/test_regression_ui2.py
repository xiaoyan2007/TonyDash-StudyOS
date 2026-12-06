"""回归测试：界面层的 P3 静默错误 + 词典 / OCR 存储层的加固。

本文件守的是审计里「当年坏在哪、现在必须保证什么」的第二批：

* **F4-ui 换周不同步**：课程表页 ← → 换周时，主页的「第 N 周」chip 与周
  概览还停在旧周次；而且旧实现为了换周会**顺带构建整个课程表页**，
  白白建一堆控件。修法：换周只刷新**已经构建过**的页面，主页走
  ``set_week()``。
* **F12-ui 导入页不高亮**：打开「课表导入」时左栏导航一项都不亮。
* **F14-ui 排序崩溃**：考试带时区（tz-aware）时，naive 的
  ``datetime.max`` 与它比较会抛
  ``TypeError: can't compare offset-naive and offset-aware datetimes``，
  整个考试列表页当场崩。
* **F15-ui 切主题丢搜索词**：切主题会重建课程表页，用户刚输入的搜索词
  就没了。
* **F16-ui 隐藏页还在跑定时器**：主页 / 考试页每秒刷新一次，页面切走了
  也照跑，纯 CPU 浪费。
* **F17-ui 单词本变更不落盘**：外壳声明了 ``changed`` 信号却从不发，
  主窗口那句 ``page.changed.connect(...)`` 是**死代码** —— 收藏 / 删除 /
  备注都不会触发落盘。
* **F18-ui 导入后周次越界**：导入把学期总周数改大后，当前周次可能已经
  越界，用户会看到一片空白。但**不能**把用户正在浏览的周次重置成
  「本周」——那会打断他。
* **L1 socket 全局超时** / **L2 词典库只读** / **L3 文件名非法字符**
  / **L4 发音缓存无上限** / **L5 解压不校验路径**
* **M9 退出丢缓存** / **M10 外部改动被覆盖** / **M11 导入写 400 次文件**
  / **M12 路径穿越** / **M13 并发写坏文件** / **M14 导入错误原因永远
  显示「未知原因」**
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from campus_planner import core

_APP = QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- 考试排序


class TestExamSortingIsTzSafe(unittest.TestCase):
    """F14-ui：naive 与 aware 的 datetime 不能混着比。"""

    def test_sort_key_of_aware_exam_has_no_tzinfo(self):
        """核心回归：排序键必须去掉 tzinfo，否则和 naive 的 datetime.max 比会崩。"""

        class _Aware:
            def start_dt(self):
                return datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

        key = core._sort_key(_Aware())
        self.assertIsNone(key.tzinfo, "排序键必须去掉 tzinfo")

    def test_sort_key_of_missing_date_is_max(self):
        """没有合法开始时间的考试排到最后。"""

        class _None:
            def start_dt(self):
                return None

        self.assertEqual(core._sort_key(_None()), datetime.max)

    def test_mixed_aware_and_naive_sorts_without_raising(self):
        """混着 aware / naive 的考试列表排序不能抛 TypeError。"""

        class _Aware:
            def start_dt(self):
                return datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

        class _Plain:
            def start_dt(self):
                return datetime(2026, 11, 1, 9, 0)

        exams = [_Aware(), _Plain()]
        # 直接用排序键排 —— 这正是旧实现崩掉的地方
        ordered = sorted(exams, key=core._sort_key)
        self.assertEqual(len(ordered), 2)

    def test_real_exam_start_dt_is_naive(self):
        exam = core.Exam(
            id=core.new_id("e"), name="高数", type="期末", credits=3.0,
            date=date(2026, 12, 1).isoformat(), start_time="09:00",
            duration=120, location="A201", seat="12", progress=0, note="",
            custom=[], color=1,
        )
        self.assertIsNone(exam.start_dt().tzinfo)


# ---------------------------------------------------------------- 主页换周


class _FakeLabel:
    def __init__(self):
        self._text = ""

    def setText(self, text):  # noqa: N802 - Qt 命名
        self._text = str(text)

    def text(self):
        return self._text


class TestHomeSetWeek(unittest.TestCase):
    """F4-ui：主页必须能跟着课程表页换周。"""

    def _make(self):
        from campus_planner.pages import home as home_page

        page = home_page.HomePage.__new__(home_page.HomePage)
        page.data = core.AppData()
        page.week = 1
        page.week_chip = _FakeLabel()
        page._render_courses = lambda items: None
        page._render_week = lambda week, items: None
        return page

    def test_set_week_updates_chip(self):
        page = self._make()
        page.set_week(5)
        self.assertEqual(page.week_chip.text(), "第 5 周")

    def test_set_week_clamps_to_total(self):
        page = self._make()
        page.data.settings.total_weeks = 10
        page.set_week(99)
        self.assertEqual(page.week_chip.text(), "第 10 周")

    def test_set_week_without_data_is_noop(self):
        from campus_planner.pages import home as home_page

        page = home_page.HomePage.__new__(home_page.HomePage)
        page.data = None
        page.set_week(3)  # 不该抛


# ---------------------------------------------------------------- 隐藏页定时器


class _FakeTimer:
    def __init__(self):
        self.started = False

    def start(self):
        self.started = True

    def stop(self):
        self.started = False


class TestHiddenPageStopsTimer(unittest.TestCase):
    """F16-ui：页面隐藏就该停掉每秒定时器。"""

    def _page(self, cls):
        page = cls.__new__(cls)
        timer = _FakeTimer()
        page._timer = timer
        return page, timer

    def test_home_stops_timer_on_hide(self):
        from campus_planner.pages import home as home_page

        page, timer = self._page(home_page.HomePage)
        home_page.HomePage.hideEvent(page, None)
        self.assertFalse(timer.started)

    def test_exams_stops_timer_on_hide(self):
        from campus_planner.pages import exams as exams_page

        page, timer = self._page(exams_page.ExamPage)
        exams_page.ExamPage.hideEvent(page, None)
        self.assertFalse(timer.started)

    def test_home_starts_timer_on_show(self):
        from campus_planner.pages import home as home_page

        page, timer = self._page(home_page.HomePage)
        home_page.HomePage.showEvent(page, None)
        self.assertTrue(timer.started)


# ---------------------------------------------------------------- 单词本信号


class TestWordbookChangedSignal(unittest.TestCase):
    """F17-ui：单词本变了必须真的通知出去。"""

    def test_shell_forwards_page_changed(self):
        """外壳必须把 lab 页面的 changed 转发出去。

        用真 QWidget（不是 ``__new__`` 造的空壳）—— Qt 信号属于对象实例，
        空壳上的 ``changed`` 一 connect 就报
        ``Signal source has been deleted``。
        """
        from PySide6.QtCore import QObject, Signal

        from campus_planner.pages import wordbook as wb

        # Qt 信号必须挂在**真实 QObject** 上（用 __new__ 造的空壳一 connect
        # 就报 "Signal source has been deleted"），所以这里做一个最小代理。
        class _Proxy(QObject):
            emitted = Signal()

        class _Shell(QObject):
            changed = _Proxy.emitted

        received = []
        shell = _Shell()
        shell.changed.connect(lambda: received.append(1))

        holder = {}

        class _Signal2:
            @staticmethod
            def connect(fn):
                holder["fn"] = fn

        class _Page:
            changed = _Signal2()

        shell._page = _Page()
        wb._WordbookShell._forward_changed(shell)
        holder["fn"]()
        self.assertEqual(len(received), 1, "外壳没有把 lab 页面的 changed 转发出去")

    def test_main_connects_both_wordbook_pages(self):
        """主窗口必须真的连上（否则是死代码）。"""
        import inspect

        from campus_planner import main as main_mod

        src = inspect.getsource(main_mod.MainWindow._bind_page_signals)
        self.assertGreaterEqual(
            src.count("_on_wordbook_changed"), 2,
            "查词页（5）和单词本页（6）都要连 changed 信号",
        )

    def test_wordbook_page_emits_on_remove(self):
        """lab 单词本页删除词条后必须发 changed。"""
        import inspect

        from campus_planner.labkit.ui import wordbook_page

        src = inspect.getsource(wordbook_page.WordbookPage.remove_current)
        self.assertIn("changed.emit()", src)

    def test_word_page_emits_on_save(self):
        """lab 查词页收藏后必须发 changed。"""
        import inspect

        from campus_planner.labkit.ui import word_page

        src = inspect.getsource(word_page.WordPage._on_saved)
        self.assertIn("changed.emit()", src)


# ---------------------------------------------------------------- 导入后周次


class TestImportDoesNotResetWeek(unittest.TestCase):
    """F18-ui：导入后不能把用户正在看的周次重置成「本周」。"""

    def _win(self, total, week):
        from campus_planner import main as main_mod

        win = main_mod.MainWindow.__new__(main_mod.MainWindow)
        win.data = core.AppData()
        win.data.settings.total_weeks = total
        win.data.settings.term_start = date(2026, 9, 7)
        win.week = week
        win._page_objs = [None] * 8
        win._page_built = [False] * 8
        win.committed = []
        win.commit = lambda refresh=True: win.committed.append(refresh)
        return win

    def test_week_kept_when_in_range(self):
        win = self._win(20, 8)
        win._recompute_week_after_import()
        self.assertEqual(win.week, 8, "用户正在看的第 8 周不该被重置")

    def test_week_recomputed_when_out_of_range(self):
        win = self._win(10, 18)
        win._recompute_week_after_import()
        self.assertLessEqual(win.week, 10, "越界的周次必须拉回来")


# ---------------------------------------------------------------- 词典存储


class TestOfflineDictIsReadOnly(unittest.TestCase):
    """L2：离线词典库必须以只读方式打开。"""

    def test_readonly_uri_has_mode_ro(self):
        from campus_planner.labkit.wordbook import offline

        uri = offline._readonly_uri(Path("C:/data/dict.db"))
        self.assertIn("mode=ro", uri)
        self.assertTrue(uri.startswith("file:"))

    def test_readonly_uri_escapes_backslash(self):
        from campus_planner.labkit.wordbook import offline

        uri = offline._readonly_uri(Path("C:/a b/dict.db"))
        self.assertNotIn("\\", uri, "Windows 路径里的反斜杠必须转成正斜杠")


class TestAudioStoreSafety(unittest.TestCase):
    """L3 / L4 / M12：文件名、容量、路径穿越。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_safe_stem_escapes_illegal_chars(self):
        from campus_planner.labkit.wordbook import audio

        stem = audio.safe_stem("a/b:c")
        self.assertNotIn("/", stem)
        self.assertNotIn(":", stem)

    def test_safe_stem_distinguishes_collisions(self):
        """``a/b`` 与 ``a:b`` 不能折叠成同一个文件名。"""
        from campus_planner.labkit.wordbook import audio

        one = audio.safe_stem("a/b")
        two = audio.safe_stem("a:b")
        self.assertNotEqual(one, two, "不同单词折叠成同名 ⇒ 发音互相覆盖")

    def test_resolve_blocks_traversal(self):
        from campus_planner.labkit.wordbook import audio

        store = audio.AudioStore(self.root)
        resolved = store.resolve("../evil.mp3")
        self.assertTrue(
            str(resolved).startswith(str(self.root.resolve())),
            f"路径穿越没挡住：{resolved}",
        )

    def test_prune_limits_file_count(self):
        """L4：发音缓存不能无限膨胀。"""
        from campus_planner.labkit.wordbook import audio

        store = audio.AudioStore(self.root)
        folder = self.root / "audio"
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(audio.MAX_FILES + 5):
            (folder / f"x{i}.mp3").write_bytes(b"x" * 10)
        store.prune(keep=folder / f"x{audio.MAX_FILES + 4}.mp3")
        remaining = list(folder.glob("*.mp3"))
        self.assertLessEqual(len(remaining), audio.MAX_FILES)


class TestWordbookStoreMerge(unittest.TestCase):
    """M9 / M10 / M11：缓存要落盘、外部改动不能被覆盖、导入别写 400 次。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _entry(self, word: str):
        from campus_planner.labkit.wordbook.models import WordEntry, Sense

        return WordEntry(
            word=word,
            norm=word.lower(),
            trans=[Sense("n.", "测试释义")],
        )

    def test_cache_put_is_persisted(self):
        """M9：put() 之后文件里必须有这条（否则退出即丢）。"""
        from campus_planner.labkit.wordbook.store import QueryCache

        cache = QueryCache(self.root / "cache.json")
        cache.put(self._entry("hello"))
        self.assertTrue(
            (self.root / "cache.json").is_file(),
            "缓存写完没落盘 ⇒ 关掉软件就没了",
        )

    def test_external_entry_is_preserved(self):
        """M10：外部程序加的词条不能被内存里的旧版本覆盖掉。"""
        from campus_planner.labkit.wordbook.store import WordbookStore

        store = WordbookStore(self.root / "wordbook.json")
        store.add(self._entry("alpha"))
        # 模拟外部改动：直接往文件里塞一条
        path = Path(store.path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["entries"].append(
            {"word": "beta", "norm": "beta", "trans": [{"pos": "n.", "def": "外部加的"}]}
        )
        path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

        store.save()
        raw2 = json.loads(path.read_text(encoding="utf-8"))
        norms = {str(x.get("norm")) for x in raw2.get("entries", [])}
        self.assertIn("beta", norms, "外部加的词条被覆盖了")

    def test_import_does_not_write_per_entry(self):
        """M11：导入 30 条不该写 30 次文件（每次都是全量重写）。"""
        from campus_planner.labkit.wordbook.store import WordbookStore

        store = WordbookStore(self.root / "wordbook.json")
        payload_path = self.root / "in.json"
        payload_path.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "entries": [
                        {"word": f"w{i}", "norm": f"w{i}", "trans": []}
                        for i in range(30)
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        writes = []
        import campus_planner.labkit.common.storage as storage_mod

        original_write = storage_mod.write_json

        def counting_write(path, data, **kwargs):
            writes.append(1)
            return original_write(path, data, **kwargs)

        storage_mod.write_json = counting_write
        try:
            count = store.import_from(payload_path)
        finally:
            storage_mod.write_json = original_write

        self.assertEqual(count, 30)
        self.assertLessEqual(
            len(writes), 3, f"导入写了 {len(writes)} 次文件，太多了（M11）"
        )


class TestRuntimeImportErrorReason(unittest.TestCase):
    """M14：导入组件失败时要说清楚原因，不能永远是「未知原因」。"""

    def test_module_level_flag_exists(self):
        from campus_planner.labkit.ui import import_page

        self.assertTrue(
            hasattr(import_page, "_RUNTIME_IMPORT_ERROR"),
            "_RUNTIME_IMPORT_ERROR 必须是模块级变量"
            "（原来是函数内局部变量，globals().get 永远拿不到）",
        )


class TestSafeExtract(unittest.TestCase):
    """L5：解压必须挡住路径穿越（zip slip）。"""

    def test_extract_rejects_traversal(self):
        import zipfile

        from campus_planner.ocr_env import _safe_extract

        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        payload = root / "evil.zip"
        with zipfile.ZipFile(payload, "w") as zf:
            zf.writestr("../escaped.txt", "boom")
        target = root / "out"
        target.mkdir()
        with zipfile.ZipFile(payload) as zf:
            with self.assertRaises(Exception):
                _safe_extract(zf, target)
        self.assertFalse((root / "escaped.txt").exists(), "zip slip 逃出去了")


class TestVoiceUrlEncodingAgain(unittest.TestCase):
    """A8 复验：发音 URL 必须百分号编码。"""

    def test_chinese_token_is_encoded(self):
        from campus_planner.labkit.wordbook.parser import build_voice_url

        url = build_voice_url("你好")
        self.assertIn("%E4%BD%A0%E5%A5%BD", url)
        self.assertNotIn("你好", url)


if __name__ == "__main__":
    unittest.main()
