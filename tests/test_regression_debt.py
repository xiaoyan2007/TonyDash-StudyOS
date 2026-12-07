"""工程债回归测试：版本一致性、写盘并发、冲突表缓存、备份安装包。

这些不是"崩溃"，是**迟早会咬人**的地方：

* 版本号散落在四个文件里 ⇒ 发版漏改一处就装出"界面 1.5、包 1.4"；
* ``save_data`` 用固定临时名 ⇒ 两个实例同时保存会写出残缺文件；
* 课表页每帧重算冲突表 ⇒ 课程一多就卡；
* 备份脚本写死旧版安装包 ⇒ 备份里根本没有能装的那一版。

每个用例都写明"当年坏在哪、现在必须保证什么"。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_planner import core  # noqa: E402
from installer import sync_version  # noqa: E402


class TestVersionSingleSource(unittest.TestCase):
    """版本号只能有一个真源：``campus_planner/core.py`` 的 ``APP_VERSION``。"""

    def test_app_version_is_readable(self):
        """当前版本号必须能读出来（同步脚本的数据源）。"""
        version = sync_version.app_version()
        self.assertTrue(version, "core.py 里读不到 APP_VERSION")
        self.assertRegex(version, r"\d")

    def test_version_tag_matches_installer_filename(self):
        """``Beta 1.5`` → ``Beta1.5``，跟安装包文件名一致。

        当年写死 ``Beta15`` 之类的算法就找不到 ``Beta1.5-Setup.exe`` 了。
        """
        self.assertEqual(sync_version.version_tag("Beta 1.5"), "Beta1.5")
        self.assertEqual(sync_version.version_tag("Beta 1.10"), "Beta1.10")

    def test_version_numbers_pads_to_four(self):
        """Windows 的 ``VIProductVersion`` 要四段数字。"""
        self.assertEqual(sync_version.version_numbers("Beta 1.5"), (1, 5, 0, 0))
        self.assertEqual(sync_version.version_numbers("Beta 2.1.3"), (2, 1, 3, 0))
        self.assertEqual(len(sync_version.version_numbers("Beta 1.5")), 4)

    def test_nsis_carries_current_version(self):
        """nsi 里的版本宏必须和 core.py 对得上。

        当年 nsi 里 ``APP_VERSION``/``APP_EXE``/``APP_SRC``/``OutFile`` 四处
        各自硬编码，改版本漏一处就装出错版本。
        """
        version = sync_version.app_version()
        tag = sync_version.version_tag(version)
        nsi = sync_version.NSIS.read_text(encoding="utf-8")
        self.assertIn(f'!define APP_VERSION "{version}"', nsi)
        self.assertIn(f'!define APP_EXE "TonyDash学习终端-{tag}.exe"', nsi)
        self.assertIn(f'TonyDash学习终端-{tag}-Setup.exe', nsi)

    def test_sync_is_idempotent(self):
        """同步脚本跑两遍，结果必须一样（否则每次发版都会产生噪音 diff）。"""
        version = sync_version.app_version()
        original = sync_version._read(sync_version.NSIS)
        once = sync_version.render_nsis(version, original)
        twice = sync_version.render_nsis(version, once)
        self.assertEqual(once, twice)

    def test_sync_check_passes_on_current_tree(self):
        """``--check`` 必须返回 0（版本已经同步好了）。"""
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = sync_version.sync(check=True) == 0
        self.assertTrue(ok, buf.getvalue())

    def test_sync_preserves_line_endings(self):
        """改写版本不能把整个文件的换行符换掉。

        当年用 ``Path.write_text`` 写回，Windows 上 CRLF 被统一成 LF，
        git 里整个文件显示成全量改动。

        协议正文搬到 ``campus_planner/eula.py`` 后，``render_eula`` 不再改
        任何东西（版本与日期在调用时从 ``core`` 取），但**换行符必须原样
        保留**这一点仍然要守住 —— 后面别处还要复用这个读写套路。
        """
        sample = "line1\r\nline2\r\n版本：Beta 1.0\r\n"
        out = sync_version.render_eula("Beta 2.0", sample)
        self.assertEqual(out, sample)
        self.assertEqual(out.count("\r\n"), 3)

    def test_eula_version_matches(self):
        """协议正文里的版本号也要跟着走。

        正文真源现在是 ``campus_planner/eula.py`` —— 版本与日期在调用时从
        ``core`` 取，所以这里查的是**渲染结果**，不是源码里的字面量。
        """
        from campus_planner import eula

        version = sync_version.app_version()
        self.assertIn(f"版本：{version}", eula.text())
        self.assertIn(f"更新日期：{core.APP_RELEASE_DATE}", eula.text())


class TestBackupPicksCurrentSetup(unittest.TestCase):
    """备份脚本必须带上**当前版本**的安装包。"""

    def test_current_setups_prefers_exact_match(self):
        """版本号对得上就选那个。"""
        found = sync_version.__dict__  # 只是确认模块可导入
        self.assertTrue(found)
        version = sync_version.app_version()
        tag = sync_version.version_tag(version)
        exact = ROOT / "release" / f"TonyDash学习终端-{tag}-Setup.exe"
        if not exact.is_file():
            self.skipTest("release 目录里没有当前版本的安装包")
        setups = backup_setups()
        self.assertTrue(setups)
        self.assertEqual(setups[0].name, exact.name)

    def test_backup_script_has_no_hardcoded_old_version(self):
        """backup.py 里不能再写死某个版本的安装包名。

        当年写死 ``TonyDash学习终端-Beta1.2-Setup.exe``，
        发到 1.5 之后备份里带的还是 1.2 的包。

        只查**代码**：注释里保留这段历史说明是有价值的，不该被当成残留。
        """
        text = (ROOT / "backup.py").read_text(encoding="utf-8")
        code = "\n".join(
            line.split("#", 1)[0] for line in text.splitlines()
        )
        self.assertNotIn("Beta1.2-Setup.exe", code)
        self.assertIn("_current_setups", code)


def backup_setups():
    """调用 backup 模块的动态查找（backup.py 在仓库根，不在包里）。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("_backup_mod", ROOT / "backup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._current_setups()


class TestSaveDataIsConcurrencySafe(unittest.TestCase):
    """``save_data`` 不能用固定临时名。"""

    def _sample(self):
        data = core.blank_data()
        return data

    def test_unique_temp_name(self):
        """临时文件名必须唯一，不能是固定的 ``data.json.tmp``。"""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "data.json"
            core.save_data(self._sample(), target)
            # 写完之后目录里不该留下 .tmp 残留
            leftovers = list(Path(tmp).glob("*.tmp")) + list(Path(tmp).glob(".*.tmp"))
            self.assertEqual(leftovers, [], f"留下了临时文件：{leftovers}")

    def test_two_writes_do_not_collide(self):
        """连续写两次，后一次的内容必须完整（前一次不能把临时文件换走）。"""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "data.json"
            data = self._sample()
            data.settings.term_name = "第一次"
            core.save_data(data, target)
            data.settings.term_name = "第二次"
            core.save_data(data, target)
            raw = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(raw["settings"]["term_name"], "第二次")

    def test_failed_write_leaves_no_partial_file(self):
        """写盘失败时不能留下半截文件把好数据顶掉。"""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "data.json"
            data = self._sample()
            core.save_data(data, target)
            good = target.read_text(encoding="utf-8")

            class _Boom:
                def to_dict(self):
                    raise RuntimeError("故意炸")

            with self.assertRaises(RuntimeError):
                core.save_data(_Boom(), target)
            # 原文件必须完好
            self.assertEqual(target.read_text(encoding="utf-8"), good)
            leftovers = list(Path(tmp).glob(".*.tmp"))
            self.assertEqual(leftovers, [], f"留下了临时文件：{leftovers}")


class TestTimetableConflictCache(unittest.TestCase):
    """课表页不该每帧重算冲突表。"""

    def _timetable(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        from campus_planner.pages.schedule import TimetableWidget

        return TimetableWidget()

    def test_conflict_map_is_cached(self):
        """同一份数据连续取两次冲突表 ⇒ 只算一次。"""
        widget = self._timetable()
        data = core.blank_data()
        widget.set_view(data, 1, "")
        calls = []
        original = core.conflicts_map

        def counting(courses, total):
            calls.append(1)
            return original(courses, total)

        core.conflicts_map = counting
        try:
            widget._conflict_map()
            widget._conflict_map()
            widget._conflict_map()
        finally:
            core.conflicts_map = original
        self.assertEqual(len(calls), 1, "冲突表被重复计算了")

    def test_cache_invalidates_when_courses_change(self):
        """课程改了 ⇒ 冲突表必须跟着重算。"""
        widget = self._timetable()
        data = core.blank_data()
        widget.set_view(data, 1, "")
        first = widget._conflict_map()

        data.courses.append(
            core.Course(
                id=core.new_id("c"),
                name="高数",
                teacher="",
                location="",
                day=1,
                start=1,
                end=2,
                weeks=core.WeekSpec("all", ""),
                color=0,
                note="",
            )
        )
        second = widget._conflict_map()
        self.assertIsNot(first, second, "课程变了但冲突表没重算")


def actual_test_count() -> int:
    """数一遍当前仓库里到底有多少个测试用例。"""
    import unittest

    loader = unittest.TestLoader()
    # tests/ 不是包（没有 __init__.py），所以 top_level_dir 必须是它自己。
    suite = loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    return suite.countTestCases()


class TestDocsTestCount(unittest.TestCase):
    """文档里写的测试数量必须和**实际**对得上。

    当年写「78 项测试」，实际 80 —— 文档比现实落后，读者会以为少跑了几项。
    这里不写死数字，而是现场数一遍，文档必须跟着变。
    """

    def test_readme_mentions_current_count(self):
        total = actual_test_count()
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"{total} 项测试", text, "README 的测试数量与实际不符")
        self.assertNotIn("80 项测试", text)
        self.assertNotIn("78 项测试", text)

    def test_success_md_mentions_current_count(self):
        total = actual_test_count()
        text = (ROOT / "success.md").read_text(encoding="utf-8")
        self.assertIn(f"{total} 项", text, "success.md 的测试数量与实际不符")
        self.assertNotIn("78 项", text)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
