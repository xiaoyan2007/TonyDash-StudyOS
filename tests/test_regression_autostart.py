"""开机自动启动的回归测试。

当年坏在哪：设置页的开关和「系统里真的多了一条启动项」是两件事。
中间隔着写注册表 / 建快捷方式、权限、以及各路安全软件的清理逻辑。
只要没有跨进程验证，就会出现「界面显示开着、开机其实没启动」这种
最消耗用户信任的静默失败。

**实测踩出来的坑（这台机器上）**：往 ``HKCU\\...\\Run`` 写完启动项后，
十几秒内联想电脑管家会把这条挪到 ``Run\\LenovoDisabled`` 子键并加上
``rem|`` 前缀 —— 在 Windows 里 ``rem|`` 表示「这条被禁用」，
**开机根本不会启动**，而界面上的开关还是「开着的」。
``reg query`` 只能看到子键名、看不到值内容，所以更查不出来。
改用「启动文件夹里的快捷方式」后，30 秒后仍原地不动，才算可靠。

现在必须保证：
- 打开开关 ⇒ **启动文件夹里真的多出快捷方式**，且指向真实可执行文件；
- 关掉之后确实被移除，不留残留；
- 写失败要让设置页把开关拨回去并显示原因，不能静默；
- 设置页开关的初始状态以系统里的真实状态为准，不以设置文件为准。
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from campus_planner import autostart, widgets  # noqa: E402


def _ensure_app():
    """Switch 是 QWidget 子类，用它就得起一个 QApplication。"""
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


_APP = _ensure_app()


def _startup_listing() -> str:
    """用**另一个进程**列出启动文件夹内容。

    这是「跨进程验证」：设置页写完的东西，得有一个独立进程看得见，
    才算真的落到系统里了。
    """
    try:
        proc = subprocess.run(
            ["cmd", "/c", "dir", "/b", str(autostart.startup_dir())],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return ""
    return (proc.stdout or "") + (proc.stderr or "")


class TestAutostartModule(unittest.TestCase):
    """autostart 模块本身的行为。"""

    def test_installer_uses_same_shortcut_name(self):
        """安装包与软件内设置页必须动同一个文件，否则两边状态对不上。"""
        nsi = (Path(__file__).resolve().parents[1]
               / "installer" / "TonyDash.nsi").read_text(encoding="utf-8-sig")
        self.assertIn(autostart.SHORTCUT_NAME, nsi)
        self.assertIn("Startup", nsi)

    def test_installer_cleans_startup_on_uninstall(self):
        """卸载必须把启动快捷方式删掉，否则会留下指向已删文件的启动项。"""
        nsi = (Path(__file__).resolve().parents[1]
               / "installer" / "TonyDash.nsi").read_text(encoding="utf-8-sig")
        self.assertIn('Delete "$SMPROGRAMS\\Startup\\TonyDash学习终端.lnk"', nsi)

    def test_launch_command_quotes_path(self):
        """路径里有空格时启动命令必须带引号，否则 Windows 解析会断。"""
        cmd = autostart.launch_command()
        self.assertTrue(cmd.startswith('"'))
        self.assertIn("pythonw", cmd.lower())

    def test_launch_target_uses_pythonw(self):
        """开发模式下要走 pythonw.exe，否则开机时弹一个黑色控制台。"""
        exe, args, workdir = autostart.launch_target()
        self.assertIn("pythonw", exe.lower())
        self.assertIn("main.py", args)
        self.assertTrue(workdir)

    def test_non_windows_reports_failure(self):
        """非 Windows 上要明确说「不可用」，不能抛异常。"""
        original = autostart._is_windows
        autostart._is_windows = lambda: False
        try:
            ok, why = autostart.set_enabled(True)
        finally:
            autostart._is_windows = original
        self.assertFalse(ok)
        self.assertTrue(why)
        self.assertFalse(autostart.is_enabled())


@unittest.skipUnless(os.name == "nt", "开机自启是 Windows 特性")
class TestAutostartRealSystem(unittest.TestCase):
    """真的动系统：写进去 → 另一个进程看得到 → 删干净。

    这里**不 mock**：这件事的全部意义就在于「系统里真的多了一条」，
    mock 掉就等于没测。
    """

    def setUp(self):
        self._before = autostart.is_enabled()
        autostart.set_enabled(False)

    def tearDown(self):
        # 恢复现场：原本是开着的就还回去
        autostart.set_enabled(self._before)

    def test_enable_then_other_process_sees_it(self):
        ok, why = autostart.set_enabled(True)
        self.assertTrue(ok, why)
        self.assertTrue(autostart.is_enabled())
        self.assertTrue(autostart.shortcut_path().exists())
        # 关键断言：另一个进程也看得到这个文件
        self.assertIn(autostart.SHORTCUT_NAME, _startup_listing())

    def test_disable_removes_it(self):
        autostart.set_enabled(True)
        self.assertIn(autostart.SHORTCUT_NAME, _startup_listing())
        ok, why = autostart.set_enabled(False)
        self.assertTrue(ok, why)
        self.assertFalse(autostart.is_enabled())
        self.assertFalse(autostart.shortcut_path().exists())
        self.assertNotIn(autostart.SHORTCUT_NAME, _startup_listing())

    def test_enable_is_idempotent(self):
        ok1, _ = autostart.set_enabled(True)
        ok2, _ = autostart.set_enabled(True)
        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertTrue(autostart.is_enabled())

    def test_disable_when_absent_is_not_error(self):
        ok, why = autostart.set_enabled(False)
        self.assertTrue(ok, why)

    def test_shortcut_points_at_real_executable(self):
        autostart.set_enabled(True)
        exe, args = autostart.shortcut_target()
        self.assertTrue(exe)
        self.assertTrue(Path(exe).exists(), f"快捷方式指向的 exe 不存在：{exe}")
        self.assertIn("main.py", args)

    def test_command_points_at_real_executable(self):
        autostart.set_enabled(True)
        cmd = autostart.current_command()
        self.assertTrue(cmd)
        self.assertIn("main.py", cmd)

    def test_mechanism_reports_startup_folder(self):
        autostart.set_enabled(True)
        self.assertEqual(autostart.mechanism(), "启动文件夹")


class _FakeSwitch(widgets.Switch):
    """记录 toggled 的假开关。"""

    def __init__(self):
        super().__init__()
        self.changes: list[bool] = []
        self.toggled.connect(self.changes.append)


class _FakeHint:
    def __init__(self):
        self.text = ""
        self.style = ""

    def setText(self, text):
        self.text = text

    def setStyleSheet(self, style):
        self.style = style

    def setWordWrap(self, _flag):
        pass


class _SettingsProbe:
    """SettingsPage 上与开机自启相关的最小替身。

    直接实例化真 SettingsPage 会牵出整套 Qt 页面，测试成本高且脆；
    这里只把「开关 → 写系统 → 刷新说明」这段逻辑单独跑。
    """

    def __init__(self):
        self.autostart_switch = _FakeSwitch()
        self.autostart_hint = _FakeHint()
        self._autostart_error = ""


def _make_probe():
    """构造一个带真逻辑的探针对象（复用 SettingsPage 的方法实现）。"""
    from campus_planner.pages import settings as settings_mod

    class Probe(_SettingsProbe):
        _on_autostart = settings_mod.SettingsPage._on_autostart
        _refresh_autostart = settings_mod.SettingsPage._refresh_autostart
        _paint_autostart_hint = settings_mod.SettingsPage._paint_autostart_hint

    return Probe()


class TestSettingsAutostartSwitch(unittest.TestCase):
    """设置页开关的行为。"""

    def setUp(self):
        self._before = autostart.is_enabled()
        autostart.set_enabled(False)

    def tearDown(self):
        autostart.set_enabled(self._before)

    def test_switch_on_registers_in_system(self):
        probe = _make_probe()
        probe._on_autostart(True)
        self.assertTrue(probe.autostart_switch.isChecked())
        self.assertTrue(autostart.is_enabled())
        self.assertIn("已设置开机自启", probe.autostart_hint.text)

    def test_switch_off_removes_from_system(self):
        probe = _make_probe()
        probe._on_autostart(True)
        probe._on_autostart(False)
        self.assertFalse(probe.autostart_switch.isChecked())
        self.assertFalse(autostart.is_enabled())

    def test_failure_rolls_switch_back(self):
        """写失败时开关必须弹回去，不能留着「看起来开着」的假象。"""

        def boom(enabled):
            return False, "写入 Windows 启动项失败：模拟错误"

        original = autostart.set_enabled
        autostart.set_enabled = boom
        try:
            probe = _make_probe()
            probe.autostart_switch.setChecked(True)
            probe._on_autostart(True)
        finally:
            autostart.set_enabled = original
        self.assertFalse(probe.autostart_switch.isChecked())
        self.assertIn("模拟错误", probe.autostart_hint.text)

    def test_refresh_reads_system_not_settings(self):
        """刷新时以系统里的真实状态为准：用户在任务管理器里禁用了也要如实显示为关。"""
        probe = _make_probe()
        autostart.set_enabled(True)
        probe._refresh_autostart()
        self.assertTrue(probe.autostart_switch.isChecked())
        autostart.set_enabled(False)
        probe._refresh_autostart()
        self.assertFalse(probe.autostart_switch.isChecked())

    def test_refresh_does_not_emit_toggled(self):
        """刷新不能反过来把开关当成用户操作再写一次系统。"""
        probe = _make_probe()
        probe._refresh_autostart()
        self.assertEqual(probe.autostart_switch.changes, [])


if __name__ == "__main__":
    unittest.main()
