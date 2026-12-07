"""把版本号同步到安装脚本、协议与各处硬编码。

**为什么要有这个脚本**：版本号原来散落在好几个地方 ——
``campus_planner/core.py`` 的 ``APP_VERSION``、``installer/TonyDash.nsi`` 的四个宏、
``installer/make_eula.py`` 的协议正文。发一次版就要手工改一遍，
漏一处就会打包出「界面说 1.5、安装包说 1.4」这种事故。

现在**只有一个真源**：``campus_planner/core.py`` 里的 ``APP_VERSION``。
其余地方都由本脚本改写。

用法::

    py installer/sync_version.py            # 改写所有文件
    py installer/sync_version.py --check    # 只检查，不改（CI / 测试用）
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "campus_planner" / "core.py"
NSIS = ROOT / "installer" / "TonyDash.nsi"
EULA = ROOT / "installer" / "make_eula.py"

VERSION_RE = re.compile(r"""APP_VERSION\s*=\s*['"]([^'"]+)""")


def app_version() -> str:
    """从 ``campus_planner/core.py`` 读当前版本号。"""
    text = CORE.read_text(encoding="utf-8")
    match = VERSION_RE.search(text)
    if not match:
        raise SystemExit(f"在 {CORE} 里找不到 APP_VERSION")
    return match.group(1).strip()


def version_tag(version: str) -> str:
    """``"Beta 1.5"`` → ``"Beta1.5"``（安装包文件名的命名规则）。

    只去掉**空格**；点号要留着 —— 安装包叫 ``Beta1.5-Setup.exe``，
    把点号也滤掉就变成 ``Beta15``，反而对不上。
    """
    return version.replace(" ", "").strip()


def version_numbers(version: str) -> tuple[int, ...]:
    """``"Beta 1.5"`` → ``(1, 5, 0, 0)``；给 Windows 的 ``VIProductVersion`` 用。"""
    found = re.findall(r"\d+", version)
    if not found:
        return (0, 0, 0, 0)
    nums = [int(n) for n in found]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums[:4])


def _sub_line(text: str, pattern: str, replacement: str) -> str:
    """按行替换 —— 替换串里的 ``\\`` 不会被当成转义。"""
    return re.sub(pattern, lambda _m: replacement, text, count=1, flags=re.M)


def _read(path: Path) -> str:
    """读文件，**保留原始换行符**。

    ``Path.read_text()`` 在 Windows 上会把 ``\\r\\n`` 统一成 ``\\n``，
    再写回去就变成了纯 ``\\n`` —— 整个文件在 git 里显示成全量改动。
    这里统一用 ``newline=""``：读进来是什么换行，写出去就是什么换行。
    """
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write(path: Path, text: str) -> None:
    """写文件，同样保留原始换行符。"""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def render_nsis(version: str, original: str) -> str:
    """把 nsi 里的版本相关行换成新版本。"""
    tag = version_tag(version)
    quad = ".".join(str(n) for n in version_numbers(version))

    text = _sub_line(
        original,
        r"^; TonyDash学习终端 [^\r\n]* installer \(NSIS 3 / Unicode\)",
        f"; TonyDash学习终端 {version} installer (NSIS 3 / Unicode)",
    )
    text = _sub_line(text, r'^!define APP_VERSION "[^\r\n]*"', f'!define APP_VERSION "{version}"')
    text = _sub_line(
        text,
        r'^!define APP_EXE "[^\r\n]*"',
        f'!define APP_EXE "TonyDash学习终端-{tag}.exe"',
    )
    text = _sub_line(
        text,
        r'^!define APP_SRC "[^\r\n]*"',
        f'!define APP_SRC "..\\release\\TonyDash学习终端-{tag}"',
    )
    text = _sub_line(
        text,
        r'^OutFile "[^\r\n]*-Setup\.exe"',
        f'OutFile "..\\release\\TonyDash学习终端-{tag}-Setup.exe"',
    )
    text = _sub_line(text, r'^VIProductVersion "[^\r\n]*"', f'VIProductVersion "{quad}"')
    text = _sub_line(
        text, r'^VIAddVersionKey "ProductVersion" "[^\r\n]*"', f'VIAddVersionKey "ProductVersion" "{quad}"'
    )
    text = _sub_line(text, r'^VIAddVersionKey "FileVersion" "[^\r\n]*"', f'VIAddVersionKey "FileVersion" "{quad}"')
    return text


def render_eula(version: str, original: str) -> str:
    """协议正文里的版本行 —— **现在不用改了**。

    协议正文搬到了 ``campus_planner/eula.py``，那里的「版本：」「更新日期：」
    两行在调用时从 ``core.APP_VERSION`` / ``core.APP_RELEASE_DATE`` 直接取，
    不再是硬编码的字符串，所以本函数**原样返回**。

    保留这个函数是为了不打断既有调用方与测试；发版时只需要跑
    ``py installer/make_eula.py`` 重新生成 ``EULA.txt`` / ``EULA.rtf``。
    """
    return original


def sync(check: bool = False) -> int:
    version = app_version()
    changes: list[str] = []

    for path, renderer in ((NSIS, render_nsis), (EULA, render_eula)):
        original = _read(path)
        updated = renderer(version, original)
        if updated == original:
            continue
        if check:
            changes.append(str(path.relative_to(ROOT)))
            continue
        _write(path, updated)
        changes.append(f"{path.relative_to(ROOT)}（已更新）")

    if check:
        if changes:
            print("以下文件的版本号和 core.py 对不上：")
            for item in changes:
                print(f"  - {item}")
            print(f"请运行：py {Path(__file__).relative_to(ROOT)}")
            return 1
        print(f"版本一致：{version}")
        return 0

    if changes:
        print(f"已同步到 {version}：")
        for item in changes:
            print(f"  - {item}")
    else:
        print(f"本来就是 {version}，没有要改的。")
    return 0


def main() -> int:
    check = "--check" in sys.argv[1:]
    return sync(check=check)


if __name__ == "__main__":
    raise SystemExit(main())
