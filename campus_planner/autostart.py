r"""开机自动启动。

**主机制：启动文件夹里的快捷方式**（``%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup``）。
**备用机制：注册表 ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`` 里的启动项。**

为什么主机制不是注册表 —— 这是实测踩出来的坑：

    写进 Run 键之后十几秒，联想电脑管家（Lenovo PC Manager / LenovoPcManagerService）
    会把这条从 Run 键挪到 ``Run\\LenovoDisabled`` 子键，并把值改成 ``rem|<命令>``。
    ``rem|`` 前缀在 Windows 里表示「这条被禁用」⇒ **开机根本不会启动**，
    而界面上开关还是「开着的」。

    写进启动文件夹的快捷方式不会被管家软件动（本机实测 30 秒后仍在原位），
    所以它才是可靠的那一个。注册表那条退居备用：万一目标机器上 PowerShell
    不可用，至少还有一条能用的路子。

两种机制都不需要管理员权限，都只动当前用户，卸载时删掉即可，不留痕迹。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

#: 备用机制的注册表路径（当前用户级）。
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

#: 备用机制的值名。安装包（NSIS）里写的也是这个名字，两边必须一致。
VALUE_NAME = "TonyDash学习终端"

#: 启动文件夹里的快捷方式文件名（主机制）。
SHORTCUT_NAME = "TonyDash学习终端.lnk"

#: 仓库根目录（campus_planner/ 的上一级），开发模式下 main.py 在这里。
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _is_windows() -> bool:
    return os.name == "nt"


# ---------------------------------------------------------------- 路径


def startup_dir() -> Path:
    """当前用户的「启动」文件夹。"""
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return Path.home() / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup"
    return Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup"


def shortcut_path() -> Path:
    """启动文件夹里我们那个快捷方式的完整路径。"""
    return startup_dir() / SHORTCUT_NAME


# ---------------------------------------------------------------- 命令


def launch_target() -> tuple[str, str, str]:
    """返回 ``(可执行文件, 参数, 工作目录)``。

    - 打包后的 exe：直接指向自己，没有参数。
    - 开发模式：走 ``pythonw.exe``（开机时不要弹一个黑色控制台窗口），
      参数是仓库里的 ``main.py``。
    """
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return exe, "", str(Path(exe).parent)
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = exe
    main_py = PROJECT_ROOT / "main.py"
    return str(pythonw), f'"{main_py}"', str(PROJECT_ROOT)


def launch_command() -> str:
    """命令行形式的启动命令（含引号，路径里有空格也不会坏）。"""
    exe, args, _workdir = launch_target()
    return f'"{exe}" {args}'.strip()


# ---------------------------------------------------------------- PowerShell


def _powershell() -> str | None:
    for name in ("powershell", "pwsh"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _run_powershell(script: str, timeout: float = 25.0) -> tuple[bool, str]:
    """跑一段 PowerShell，返回 ``(是否成功, 输出)``。

    用 ``CREATE_NO_WINDOW`` 避免弹一个黑框；不依赖 PowerShell 执行策略
    （``-Command`` 传的是内联命令，不受 Restricted 策略影响）。
    """
    exe = _powershell()
    if not exe:
        return False, "系统里找不到 PowerShell。"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"调用 PowerShell 失败：{exc}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        return False, f"PowerShell 执行失败：{detail}"
    return True, (proc.stdout or "").strip()


def _ps_quote(text: str) -> str:
    """把字符串安全地嵌进 PowerShell 单引号字符串里。"""
    return "'" + str(text).replace("'", "''") + "'"


# ---------------------------------------------------------------- 快捷方式


def create_shortcut() -> tuple[bool, str]:
    """在启动文件夹里创建快捷方式（主机制）。"""
    if not _is_windows():
        return False, "当前系统不是 Windows，开机自动启动不可用。"
    target = shortcut_path()
    exe, args, workdir = launch_target()
    script = (
        "$ErrorActionPreference = 'Stop';"
        f"$dir = {_ps_quote(str(target.parent))};"
        "if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null };"
        "$OutputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
        "$s = New-Object -ComObject WScript.Shell;"
        f"$l = $s.CreateShortcut({_ps_quote(str(target))});"
        f"$l.TargetPath = {_ps_quote(exe)};"
        f"$l.Arguments = {_ps_quote(args)};"
        f"$l.WorkingDirectory = {_ps_quote(workdir)};"
        "$l.WindowStyle = 7;"
        "$l.Save();"
        "Write-Output 'ok';"
    )
    ok, out = _run_powershell(script)
    if not ok:
        return False, out
    if not target.exists():
        return False, "快捷方式创建后没有找到文件，请检查启动文件夹权限。"
    return True, ""


def remove_shortcut() -> tuple[bool, str]:
    """删掉启动文件夹里的快捷方式。"""
    target = shortcut_path()
    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        return False, f"删除启动快捷方式失败：{exc}"
    return True, ""


def shortcut_target() -> tuple[str, str]:
    """读回快捷方式的目标与参数；读不到返回 ``("", "")``。"""
    target = shortcut_path()
    if not target.exists():
        return "", ""
    script = (
        "$OutputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
        "$s = New-Object -ComObject WScript.Shell;"
        f"$l = $s.CreateShortcut({_ps_quote(str(target))});"
        "Write-Output ($l.TargetPath + '||' + $l.Arguments);"
    )
    ok, out = _run_powershell(script)
    if not ok or "||" not in out:
        return "", ""
    exe, _, args = out.partition("||")
    return exe.strip(), args.strip()


# ---------------------------------------------------------------- 注册表备用


def _reg_read(value_name: str = VALUE_NAME) -> str:
    if not _is_windows():
        return ""
    try:
        import winreg
    except ImportError:  # pragma: no cover - 非 Windows 环境
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
    except (FileNotFoundError, OSError):
        return ""
    return str(value).strip()


def _reg_write(enabled: bool, value_name: str = VALUE_NAME) -> tuple[bool, str]:
    if not _is_windows():
        return False, "当前系统不是 Windows，开机自动启动不可用。"
    try:
        import winreg
    except ImportError:  # pragma: no cover - 非 Windows 环境
        return False, "当前 Python 环境缺少 winreg 模块。"
    try:
        if enabled:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.SetValueEx(
                    key, value_name, 0, winreg.REG_SZ, launch_command()
                )
        else:
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
                ) as key:
                    winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass
    except OSError as exc:
        return False, f"写入 Windows 启动项失败：{exc}"
    return True, ""


# ---------------------------------------------------------------- 对外接口


def is_enabled() -> bool:
    """开机自启当前是否生效。

    以**启动文件夹里的快捷方式**为准（那是可靠的那个）；注册表那条
    只作为 PowerShell 不可用时的兜底。
    """
    if not _is_windows():
        return False
    if shortcut_path().exists():
        return True
    return bool(_reg_read())


def current_command() -> str:
    """当前登记的启动命令描述（给界面显示用）。"""
    if not _is_windows():
        return ""
    exe, args = shortcut_target()
    if exe:
        return f'"{exe}" {args}'.strip()
    reg = _reg_read()
    return reg


def mechanism() -> str:
    """当前用的是哪条机制 —— 给界面显示，让用户知道它到底靠不靠谱。"""
    if not _is_windows():
        return "不可用"
    if shortcut_path().exists():
        return "启动文件夹"
    if _reg_read():
        return "注册表启动项"
    return ""


def set_enabled(enabled: bool) -> tuple[bool, str]:
    """打开 / 关闭开机自启。

    返回 ``(是否成功, 失败原因)``：成功时原因为空串。
    失败一律返回原因，**不抛异常** —— 设置页要把它显示给用户，
    不能因为一个权限问题让程序崩掉。
    """
    if not _is_windows():
        return False, "当前系统不是 Windows，开机自动启动不可用。"

    if enabled:
        ok, why = create_shortcut()
        if ok:
            # 顺带清掉旧的注册表启动项，避免两条机制同时存在 → 开机启动两次。
            _reg_write(False)
            return True, ""
        # 主机制失败 → 退回注册表（哪怕被管家软件禁用，也比完全没开强）。
        reg_ok, reg_why = _reg_write(True)
        if reg_ok:
            return True, ""
        return False, f"{why}；改用注册表启动项也失败了：{reg_why}"

    # 关闭：两条机制都要清干净。
    ok, why = remove_shortcut()
    reg_ok, _reg_why = _reg_write(False)
    if not ok:
        return False, why
    if not reg_ok:
        return False, "快捷方式已删除，但注册表里的启动项没能清掉。"
    return True, ""
