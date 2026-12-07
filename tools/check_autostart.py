"""开机自动启动的实测脚本：真的往系统里写一条启动项，再读回来。

为什么要有这个脚本：「设置页的开关显示成开了」**不等于**「系统里真的
多了一条启动项」。中间隔着写文件 / 写注册表、权限、以及各路安全软件的
清理逻辑。唯一可信的验收方式是：

1. 打开开关 → 用**另一个进程**确认「启动」文件夹里真的多了一个快捷方式；
2. 读回快捷方式的目标，确认它指向真实存在的可执行文件；
3. 关闭开关 → 再用另一个进程确认那条真的没了；
4. 全程不留下残留。

用法::

    py tools/check_autostart.py          # 打开 → 验证 → 关闭 → 验证
    py tools/check_autostart.py --keep   # 只打开并保留（便于手工去
                                         # 「任务管理器 → 启动应用」里看）

**注意**：本机实测联想电脑管家会把写进注册表 Run 键的条目挪到
``Run\\LenovoDisabled`` 并加 ``rem|`` 前缀（＝禁用），开机不会启动。
所以这里的主机制是「启动文件夹快捷方式」，注册表只作兜底。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_planner import autostart  # noqa: E402

GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
RESET = "\033[0m"


def _color(text: str, code: str) -> str:
    if os.name != "nt":
        return text
    return f"{code}{text}{RESET}"


def _startup_listing() -> str:
    """用另一个进程（cmd /c dir）列出启动文件夹内容。"""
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


def show(title: str, expect: bool = True) -> bool:
    """检查当前状态。expect=True 要求「存在」，expect=False 要求「不存在」。"""
    listing = _startup_listing()
    present = autostart.SHORTCUT_NAME in listing and autostart.is_enabled()
    ok = present == expect
    mark = _color("✔", GREEN) if ok else _color("✘", RED)
    print(f"{mark} {title}")
    for line in listing.splitlines():
        if "TonyDash" in line:
            print(f"    {line.strip()}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true",
                        help="只打开并保留启动项，不做收尾清理")
    args = parser.parse_args()

    if os.name != "nt":
        print("这不是 Windows，开机自动启动不可用。")
        return 1

    print("=== 开机自动启动实测 ===\n")
    print(f"启动文件夹：{autostart.startup_dir()}")
    print(f"快捷方式名：{autostart.SHORTCUT_NAME}")
    print(f"启动命令：{autostart.launch_command()}\n")

    failures = 0

    print("[1] 关闭状态下查一次")
    if autostart.is_enabled():
        print(_color("    原本是开着的，先关掉", YELLOW))
        autostart.set_enabled(False)
    if not show("关闭时不应存在", expect=False):
        failures += 1

    print("\n[2] 打开开关")
    ok, why = autostart.set_enabled(True)
    if not ok:
        print(_color(f"    写入失败：{why}", RED))
        return 1
    print("    set_enabled(True) 返回成功")
    if not show("打开后系统里应当多出启动项", expect=True):
        failures += 1

    print("\n[3] 读回快捷方式的目标，确认它指向真实存在的 exe")
    exe, shortcut_args = autostart.shortcut_target()
    if exe and Path(exe).exists():
        print(f"    ✔ 指向 {exe} {shortcut_args}")
    else:
        print(_color(f"    ✘ 快捷方式目标无效：{exe!r}", RED))
        failures += 1

    print("\n[4] 重复打开（应当幂等，不报错）")
    ok, why = autostart.set_enabled(True)
    if not ok:
        print(_color(f"    第二次写入失败：{why}", RED))
        failures += 1
    else:
        print("    第二次写入返回成功")

    if args.keep:
        print("\n" + _color("--keep：启动项已保留。", YELLOW))
        print("可去「任务管理器 → 启动应用」里看到 TonyDash学习终端。")
        return 1 if failures else 0

    print("\n[5] 关闭开关")
    ok, why = autostart.set_enabled(False)
    if not ok:
        print(_color(f"    删除失败：{why}", RED))
        failures += 1
    else:
        print("    set_enabled(False) 返回成功")
    if autostart.is_enabled():
        print(_color("    ✘ 关掉后仍然读得到启动项", RED))
        failures += 1
    else:
        print(_color("    ✔ 关掉后读不到启动项", GREEN))
    if autostart.SHORTCUT_NAME in _startup_listing():
        print(_color("    ✘ 另一个进程仍能查到这一条", RED))
        failures += 1
    else:
        print(_color("    ✔ 另一个进程也查不到这一条", GREEN))

    print()
    if failures:
        print(_color(f"实测失败：{failures} 项不符合预期。", RED))
        return 1
    print(_color("实测通过：开启后系统里确实多出开机自动启动项，关闭后确实被移除。", GREEN))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
