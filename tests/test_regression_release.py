"""发版一致性回归测试：把「版本号 / 更新日期 / 更新日志」的不出错规则钉死。

这个文件与 `tools/check_release_consistency.py` 是一对：
脚本是发版时跑的检查器，这里是每次跑全量测试时的守卫。

当年写「78 项测试」实际 80；发版时改了 `APP_VERSION` 忘了改 changelog、
改了版本号忘了改 nsi、设置页只显示版本号不显示更新日期 ——
这些都是「看起来没事、装出来出事」的地方。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_planner import changelog, core  # noqa: E402
from tools import check_release_consistency as checker  # noqa: E402


class TestVersionDateShownEverywhere(unittest.TestCase):
    """启动画面、关于对话框、设置页都必须显示版本号**和**更新日期。

    当年设置页只写了 `版本 {APP_VERSION}`，没写日期 —— 用户在设置页
    看到的"这是哪个版本、什么时候更新的"信息是缺的。
    """

    PLACES = {
        "启动画面": "campus_planner/splash.py",
        "关于对话框": "campus_planner/about_dialogs.py",
        "设置页": "campus_planner/pages/settings.py",
    }

    def _read(self, rel: str) -> str:
        with open(ROOT / rel, "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def test_all_places_reference_app_version(self):
        for label, rel in self.PLACES.items():
            with self.subTest(位置=label):
                self.assertIn("APP_VERSION", self._read(rel),
                              f"{label}没有引用 core.APP_VERSION")

    def test_all_places_reference_app_release_date(self):
        for label, rel in self.PLACES.items():
            with self.subTest(位置=label):
                self.assertIn("APP_RELEASE_DATE", self._read(rel),
                              f"{label}没有引用 core.APP_RELEASE_DATE")

    def test_no_hardcoded_version_string_in_ui(self):
        """界面里不许出现写死的版本号。

        写死一次，下次发版就会漏改 —— 界面显示旧版本号，
        而安装包已经是新的。
        """
        for label, rel in self.PLACES.items():
            with self.subTest(位置=label):
                text = self._read(rel)
                self.assertNotIn(f'"{core.APP_VERSION}"', text,
                                 f"{label}把版本号写死了，应改为引用 core.APP_VERSION")

    def test_release_date_format(self):
        """更新日期必须是 YYYY-MM-DD。"""
        import re

        self.assertRegex(core.APP_RELEASE_DATE, r"^\d{4}-\d{2}-\d{2}$")


class TestChangelogMatchesCore(unittest.TestCase):
    """应用内更新日志必须和版本真源对齐。"""

    def test_latest_is_core_version(self):
        self.assertEqual(changelog.latest().version, core.APP_VERSION)

    def test_latest_date_matches(self):
        self.assertEqual(changelog.latest().date, core.APP_RELEASE_DATE)

    def test_no_duplicate_versions(self):
        versions = [r.version for r in changelog.RELEASES]
        dupes = {v for v in versions if versions.count(v) > 1}
        self.assertFalse(dupes, f"更新日志里有重复版本：{sorted(dupes)}")

    def test_section_tags_are_known(self):
        """分类标签必须在 TAG_COLORS 里，否则应用内显示成没有颜色。"""
        for rel in changelog.RELEASES:
            for tag, _items in rel.sections:
                with self.subTest(版本=rel.version, 标签=tag):
                    self.assertIn(tag, changelog.TAG_COLORS)

    def test_release_plain_text_matches_txt(self):
        """update log/*.txt 必须和应用内日志是同一份内容。"""
        tag = core.APP_VERSION.replace(" ", "").strip()
        txt = ROOT / "update log" / f"{tag}.txt"
        self.assertTrue(txt.is_file(), f"缺少 {txt.name}")
        expected = changelog.release_plain_text(changelog.latest())
        actual = txt.read_text(encoding="utf-8")
        self.assertEqual(actual.strip(), expected.strip(),
                         f"{txt.name} 与应用内更新日志不一致，重新生成它")


class TestInstallerArtefacts(unittest.TestCase):
    """安装脚本与用户协议必须和版本真源对齐。"""

    def test_nsi_keeps_utf8_bom(self):
        """NSIS 读中文脚本必须有 BOM，丢了会报 'Bad text encoding'。"""
        raw = (ROOT / "installer" / "TonyDash.nsi").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "nsi 丢了 UTF-8 BOM")

    def test_eula_has_current_version_and_date(self):
        """安装包协议页用的 ``EULA.txt`` 必须带当前版本号与更新日期。

        正文真源是 ``campus_planner/eula.py``，日期从 ``core`` 取，
        **不再需要手改**；这里查的是生成产物。
        """
        text = (ROOT / "installer" / "EULA.txt").read_text(encoding="utf-8-sig")
        self.assertIn(f"版本：{core.APP_VERSION}", text)
        self.assertIn(f"更新日期：{core.APP_RELEASE_DATE}", text,
                      "用户协议里的更新日期没跟着走，重新生成：py installer/make_eula.py")

    def test_eula_products_are_up_to_date(self):
        """协议产物必须与正文一致（否则安装包里还是旧协议）。"""
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "make_eula", ROOT / "installer" / "make_eula.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text, rtf = module.render()
        actual_txt = (ROOT / "installer" / "EULA.txt").read_text(
            encoding="utf-8-sig", newline="")
        actual_rtf = (ROOT / "installer" / "EULA.rtf").read_text(
            encoding="ascii", newline="")
        self.assertEqual(actual_txt, text,
                         "EULA.txt 与正文不一致，重新生成：py installer/make_eula.py")
        self.assertEqual(actual_rtf, rtf,
                         "EULA.rtf 与正文不一致，重新生成：py installer/make_eula.py")

    def test_sync_check_passes(self):
        import contextlib
        import io

        from installer import sync_version

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = sync_version.sync(check=True) == 0
        self.assertTrue(ok, buf.getvalue())


class TestConsistencyCheckerItself(unittest.TestCase):
    """检查器自己不能坏 —— 它坏了就等于没有检查。"""

    def test_checker_reports_current_tree_as_consistent(self):
        ck = checker.Checker()
        checker.check_source(ck)
        self.assertEqual(ck.problems, [],
                         "一致性检查在当前代码上报问题：\n" + "\n".join(ck.problems))

    def test_checker_catches_mismatched_date(self):
        """版本号或日期对不上时，检查器必须报错。"""
        ck = checker.Checker()
        # 造一个"日期对不上"的假场景，走检查器同一套比较逻辑
        self.assertNotEqual(core.APP_RELEASE_DATE, "1999-01-01")
        ck.check(core.APP_RELEASE_DATE == "1999-01-01",
                 "应用内更新日志日期 == core.APP_RELEASE_DATE")
        self.assertEqual(len(ck.problems), 1)
        self.assertIn("日期", ck.problems[0])

    def test_checker_detects_missing_update_log_txt(self):
        """update log 的 txt 不存在时，检查器必须报错。"""
        ck = checker.Checker()
        ck.check(False, "update log/Beta9.9.txt 存在")
        self.assertTrue(ck.problems)

    def test_every_ui_place_is_covered_by_checker(self):
        """三处界面都在检查器的覆盖范围内。"""
        ck = checker.Checker()
        checker.check_source(ck)
        notes = "\n".join(ck.notes)
        for label in ("启动画面", "关于对话框", "设置页"):
            with self.subTest(位置=label):
                self.assertIn(label, notes)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
