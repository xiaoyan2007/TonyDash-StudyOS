"""用户协议回归测试网。

**当年坏在哪**

1. 协议正文只写在 ``installer/make_eula.py`` 里 —— 软件里**根本没有协议入口**，
   用户装完想再翻一遍，只能去安装目录里找 ``EULA.txt``。
2. 协议里的「版本：」「更新日期：」两行是硬编码的，每次发版都要手工改；
   漏一处就装出「界面写 12-07、协议页写 11-05」的错。
3. 协议正文比软件实际行为**落后**：软件早就支持开机自动启动、安装向导的
   可选组件、卸载清理快捷方式，协议里一个字都没提；也没交代第三方组件
   （Python / PySide6 / 有道词典）的许可。

**现在必须保证什么**

- 协议正文只有一份（``campus_planner/eula.py``），版本号与更新日期从
  ``core`` 取，**不需要任何手工同步**。
- 安装包协议页的产物（``EULA.txt`` / ``EULA.rtf``）与正文一致。
- 软件内能打开协议（关于对话框 + 设置页两个入口），且显示的版本与日期
  与软件当前版本一致。
- 协议覆盖软件真实存在的行为：开机自动启动、安装组件、第三方许可。
"""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from campus_planner import core, eula  # noqa: E402

EULA_TXT = ROOT / "installer" / "EULA.txt"
EULA_RTF = ROOT / "installer" / "EULA.rtf"
MAKE_EULA = ROOT / "installer" / "make_eula.py"


def _load_make_eula():
    spec = importlib.util.spec_from_file_location("make_eula_mod", MAKE_EULA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEulaSingleSource(unittest.TestCase):
    """协议正文只有一份，版本与日期自动跟随。"""

    def test_version_and_date_come_from_core(self):
        self.assertEqual(eula.version(), core.APP_VERSION)
        self.assertEqual(eula.updated(), core.APP_RELEASE_DATE)

    def test_text_contains_current_version_and_date(self):
        text = eula.text()
        self.assertIn(f"版本：{core.APP_VERSION}", text)
        self.assertIn(f"更新日期：{core.APP_RELEASE_DATE}", text)

    def test_title_uses_app_name(self):
        self.assertEqual(eula.title(), f"{core.APP_NAME} 用户协议")

    def test_no_hardcoded_version_in_source(self):
        """协议模块里**不许**再出现硬编码的版本号或日期。

        当年就是这里写死了 ``版本：Beta 1.5``，每次发版都得手改。
        """
        src = (ROOT / "campus_planner" / "eula.py").read_text(encoding="utf-8")
        self.assertNotIn(f"版本：{core.APP_VERSION}", src,
                         "协议正文里写死了版本号，应该从 core 取")
        self.assertNotIn(f"更新日期：{core.APP_RELEASE_DATE}", src,
                         "协议正文里写死了更新日期，应该从 core 取")

    def test_maker_has_no_hardcoded_version(self):
        """生成脚本里也不该有硬编码的版本行。"""
        src = MAKE_EULA.read_text(encoding="utf-8")
        self.assertNotIn(f"版本：{core.APP_VERSION}", src)


class TestEulaProducts(unittest.TestCase):
    """安装包协议页的产物必须与正文一致。"""

    def test_products_exist(self):
        self.assertTrue(EULA_TXT.is_file(), "缺少 installer/EULA.txt")
        self.assertTrue(EULA_RTF.is_file(), "缺少 installer/EULA.rtf")

    def test_txt_matches_rendered_text(self):
        module = _load_make_eula()
        text, _ = module.render()
        actual = EULA_TXT.read_text(encoding="utf-8-sig", newline="")
        self.assertEqual(actual, text,
                         "EULA.txt 与协议正文不一致，重新生成：py installer/make_eula.py")

    def test_rtf_matches_rendered_text(self):
        module = _load_make_eula()
        _, rtf = module.render()
        actual = EULA_RTF.read_text(encoding="ascii", newline="")
        self.assertEqual(actual, rtf,
                         "EULA.rtf 与协议正文不一致，重新生成：py installer/make_eula.py")

    def test_txt_has_bom(self):
        """记事本打开中文不乱码 —— 需要 UTF-8 BOM。"""
        self.assertTrue(EULA_TXT.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_rtf_is_ascii_only(self):
        """NSIS 的协议页按 ANSI 读 RTF —— 里面不能有非 ASCII 字节。"""
        raw = EULA_RTF.read_bytes()
        self.assertTrue(all(byte < 128 for byte in raw),
                        "EULA.rtf 含非 ASCII 字节，NSIS 协议页会显示乱码")

    def test_rtf_contains_version_and_date(self):
        """RTF 里也有版本与日期（转义后的中文仍要能搜到「Beta 1.5」）。"""
        raw = EULA_RTF.read_text(encoding="ascii")
        self.assertIn("Beta 1.5", raw)
        self.assertIn("2026", raw)

    def test_check_mode_passes(self):
        """``--check`` 必须返回 0。"""
        module = _load_make_eula()
        argv = sys.argv
        sys.argv = ["make_eula.py", "--check"]
        try:
            code = module.main()
        finally:
            sys.argv = argv
        self.assertEqual(code, 0, "EULA 产物与正文不一致")


class TestEulaContent(unittest.TestCase):
    """协议正文要覆盖软件真实存在的行为。"""

    def test_covers_autostart(self):
        """软件支持开机自动启动，协议必须写清楚。"""
        text = eula.text()
        self.assertIn("开机自动启动", text)
        self.assertIn("启动", text)

    def test_covers_uninstall_shortcut_cleanup(self):
        text = eula.text()
        self.assertIn("卸载", text)
        self.assertIn("快捷方式", text)

    def test_covers_third_party_licenses(self):
        """第三方组件的许可必须交代。"""
        text = eula.text()
        self.assertIn("PySide6", text)
        self.assertIn("有道", text)

    def test_covers_offline_and_network(self):
        """联网范围要写清楚（只有词典查询联网）。"""
        text = eula.text()
        self.assertIn("离线", text)
        self.assertIn("联网", text)

    def test_has_eight_sections(self):
        """八个章节，标题带中文序号。"""
        headings = [h for h, _ in eula.SECTIONS]
        self.assertEqual(len(headings), 8)
        self.assertTrue(headings[0].startswith("一、"))
        self.assertTrue(headings[-1].startswith("八、"))

    def test_items_are_numbered(self):
        """每条条款都要有编号。"""
        lines = eula.lines()
        for heading, items in eula.SECTIONS:
            self.assertIn(heading, lines)
            for index, item in enumerate(items, start=1):
                self.assertIn(f"{index}. {item}", lines)

    def test_html_has_all_sections(self):
        html = eula.html()
        self.assertIn("eula-title", html)
        for heading, _ in eula.SECTIONS:
            self.assertIn(heading, html)
        self.assertIn(core.APP_VERSION, html)
        self.assertIn(core.APP_RELEASE_DATE, html)


class TestEulaInApp(unittest.TestCase):
    """软件内必须能打开协议。"""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_about_dialog_has_eula_entry(self):
        """关于对话框里有「用户协议」按钮。"""
        src = (ROOT / "campus_planner" / "about_dialogs.py").read_text(encoding="utf-8")
        self.assertIn("class EulaDialog", src)
        self.assertIn("_show_eula", src)
        self.assertIn('"用户协议"', src)

    def test_settings_page_has_eula_entry(self):
        """设置页关于卡里有「用户协议」按钮。"""
        src = (ROOT / "campus_planner" / "pages" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("eula_requested", src)

    def test_main_window_wires_eula(self):
        """主窗口把设置页的信号接到弹窗上。"""
        src = (ROOT / "campus_planner" / "main.py").read_text(encoding="utf-8")
        self.assertIn("eula_requested.connect", src)
        self.assertIn("def show_eula", src)

    def test_eula_dialog_builds(self):
        """弹窗能构建出来。"""
        from campus_planner.about_dialogs import EulaDialog

        dialog = EulaDialog()
        try:
            self.assertIsNotNone(dialog.browser)
            html = dialog.browser.toHtml()
            self.assertIn("用户协议", html)
        finally:
            dialog.close()
            dialog.deleteLater()

    def test_eula_dialog_shows_current_version(self):
        """弹窗副标题里的版本与日期跟软件一致。"""
        from campus_planner.about_dialogs import EulaDialog

        dialog = EulaDialog()
        try:
            self.assertIn(core.APP_VERSION, dialog.subtitle_label.text())
            self.assertIn(core.APP_RELEASE_DATE, dialog.subtitle_label.text())
        finally:
            dialog.close()
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
