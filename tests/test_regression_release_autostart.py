# -*- coding: utf-8 -*-
"""打包自检开关的回归测试：main.py 必须保留 --autostart-selftest。

当年坏在哪：打包后的 exe 走的是 frozen 分支（launch_target 指自己），
和开发态（指 pythonw + main.py）完全不同的两条路。开发态测通了不代表
装出来的机器能用，所以必须有一个能在打包版里跑的开关。
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN_PY = ROOT / "main.py"


class TestAutostartSelftestSwitch(unittest.TestCase):
    """main.py 的 --autostart-selftest 开关。"""

    def setUp(self) -> None:
        self.source = MAIN_PY.read_text(encoding="utf-8")

    def test_switch_exists(self) -> None:
        self.assertIn('"--autostart-selftest" in sys.argv', self.source)

    def test_switch_turns_on_offscreen_platform(self) -> None:
        # 自检必须在没有显示器的机器上也能跑。
        block = self.source.split("if autostart_selftest:", 1)[1]
        self.assertIn("autostart", block)

    def test_selftest_enables_then_disables(self) -> None:
        """必须真开一次再真关一次，否则测不出「开了到底有没有生效」。"""
        block = self.source.split("if autostart_selftest:", 1)[1]
        block = block.split("if ocr_selftest:", 1)[0]
        self.assertIn("set_enabled(True)", block)
        self.assertIn("set_enabled(False)", block)

    def test_selftest_checks_shortcut_target_exists(self) -> None:
        block = self.source.split("if autostart_selftest:", 1)[1]
        block = block.split("if ocr_selftest:", 1)[0]
        self.assertIn("shortcut_target()", block)
        self.assertIn("shortcut-target-exists", block)

    def test_selftest_reports_pass_or_fail(self) -> None:
        block = self.source.split("if autostart_selftest:", 1)[1]
        block = block.split("if ocr_selftest:", 1)[0]
        self.assertIn("AUTOSTART-SELFTEST", block)
        self.assertRegex(block, r"return 0 if passed else 1")

    def test_main_keeps_lf_line_endings(self) -> None:
        """main.py 用 LF；一旦被改成 CRLF，git diff 会显示整文件改动。"""
        raw = MAIN_PY.read_bytes()
        self.assertNotIn(b"\r\n", raw)

    def test_no_unused_core_import(self) -> None:
        """main.py 里 from campus_planner import core, theme —— core 必须真的用到。"""
        self.assertRegex(self.source, r"core\.APP_(NAME|VERSION)")


class TestInstallerComponentsAreOptional(unittest.TestCase):
    """安装包的「创建桌面快捷方式」「开机自动启动」必须真的可选。"""

    def setUp(self) -> None:
        nsi_path = ROOT / "installer" / "TonyDash.nsi"
        self.nsi = nsi_path.read_text(encoding="utf-8-sig")

    def test_desktop_shortcut_is_its_own_section(self) -> None:
        self.assertIn('Section "创建桌面快捷方式" SecDesktop', self.nsi)

    def test_startup_is_optional_section(self) -> None:
        # /o = 可选项且默认不勾选。
        self.assertRegex(self.nsi, r'Section /o "开机自动启动" SecStartup')

    def test_main_section_does_not_force_desktop_shortcut(self) -> None:
        """以前 SecMain 里无条件建桌面快捷方式，组件页的勾选框形同虚设。"""
        main_block = self.nsi.split('Section "TonyDash学习终端（必需）" SecMain', 1)[1]
        main_block = main_block.split("SectionEnd", 1)[0]
        self.assertNotIn("$DESKTOP", main_block)

    def test_main_section_does_not_force_run_key(self) -> None:
        main_block = self.nsi.split('Section "TonyDash学习终端（必需）" SecMain', 1)[1]
        main_block = main_block.split("SectionEnd", 1)[0]
        self.assertNotIn("CurrentVersion\\\\Run", main_block)

    def test_unchecking_cleans_up_leftovers(self) -> None:
        """用户不勾时，桌面上不该残留旧快捷方式。"""
        self.assertIn('${IfNot} ${SectionIsSelected} ${SecDesktop}', self.nsi)
        self.assertIn('${IfNot} ${SectionIsSelected} ${SecStartup}', self.nsi)

    def test_uninstall_removes_startup_shortcut(self) -> None:
        uninstall = self.nsi.split('Section "Uninstall"', 1)[1]
        self.assertIn('Delete "$SMPROGRAMS\\Startup\\TonyDash学习终端.lnk"', uninstall)

    def test_startup_uses_startup_folder_not_registry(self) -> None:
        """联想管家会把 Run 键里的条目搬到禁用子键 ⇒ 只能用启动文件夹。"""
        startup = self.nsi.split('Section /o "开机自动启动" SecStartup', 1)[1]
        startup = startup.split("SectionEnd", 1)[0]
        self.assertIn("Startup", startup)
        self.assertNotIn("CurrentVersion\\\\Run", startup)


if __name__ == "__main__":
    unittest.main()
