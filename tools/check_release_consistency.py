"""发版一致性检查：把「版本号 / 更新日期 / 更新日志」在一处改对。

**为什么需要这个脚本**

版本号散落在十几个地方：``core.py`` 的真源、启动画面、关于对话框、设置页、
``changelog.py``、``update log/*.txt``、``installer/TonyDash.nsi``、
``installer/make_eula.py``、README、success.md……手工改一遍漏一处，
就会装出「界面说 1.6、安装包说 1.5」这种事故。

这个脚本把「不该错的地方」列成一张表，逐条核对，**只报告不修改**。
退出码 0 = 全部一致；非 0 = 有对不上的地方（逐条打印）。

用法::

    py tools/check_release_consistency.py                # 检查源码一致性
    py tools/check_release_consistency.py --artifacts    # 额外检查 release/ 交付物
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CORE = ROOT / "campus_planner" / "core.py"
CHANGELOG = ROOT / "campus_planner" / "changelog.py"
SPLASH = ROOT / "campus_planner" / "splash.py"
ABOUT = ROOT / "campus_planner" / "about_dialogs.py"
SETTINGS = ROOT / "campus_planner" / "pages" / "settings.py"
NSIS = ROOT / "installer" / "TonyDash.nsi"
EULA_MAKER = ROOT / "installer" / "make_eula.py"
EULA_TXT = ROOT / "installer" / "EULA.txt"
EULA_RTF = ROOT / "installer" / "EULA.rtf"
UPDATE_LOG_DIR = ROOT / "update log"
RELEASE_DIR = ROOT / "release"


class Checker:
    """收集问题，最后统一打印。"""

    def __init__(self) -> None:
        self.problems: list[str] = []
        self.notes: list[str] = []

    def ok(self, what: str) -> None:
        self.notes.append(f"[OK]   {what}")

    def fail(self, what: str, detail: str = "") -> None:
        self.problems.append(f"[FAIL] {what}" + (f" —— {detail}" if detail else ""))

    def check(self, cond: bool, what: str, detail: str = "") -> bool:
        if cond:
            self.ok(what)
        else:
            self.fail(what, detail)
        return cond


def read(path: Path) -> str:
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError as exc:  # pragma: no cover - 文件缺失属于流程错误
        return f"__READ_ERROR__{exc}"


def actual_test_count() -> int:
    import unittest

    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    return suite.countTestCases()


def check_source(ck: Checker) -> tuple[str, str, str]:
    """核对源码里所有「显示版本号 / 更新日期」的位置，返回 (版本, 日期, 版本后缀)。"""
    from campus_planner import core  # noqa: PLC0415

    version = core.APP_VERSION
    date = core.APP_RELEASE_DATE
    tag = version.replace(" ", "").strip()

    ck.check(bool(version), "core.APP_VERSION 非空", version)
    ck.check(bool(date), "core.APP_RELEASE_DATE 非空", date)
    ck.check(
        bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)),
        "APP_RELEASE_DATE 是 YYYY-MM-DD",
        date,
    )

    # ---- 界面显示位置 ----
    # 启动画面：版本号 + 更新日期
    splash_src = read(SPLASH)
    ck.check("APP_VERSION" in splash_src, "启动画面显示 APP_VERSION")
    ck.check("APP_RELEASE_DATE" in splash_src, "启动画面显示 APP_RELEASE_DATE")

    # 关于对话框：版本号 + 发布日期
    about_src = read(ABOUT)
    ck.check("APP_VERSION" in about_src, "关于对话框显示 APP_VERSION")
    ck.check("APP_RELEASE_DATE" in about_src, "关于对话框显示 APP_RELEASE_DATE")

    # 设置页：版本号 **和** 更新日期（用户明确要求两样都在）
    settings_src = read(SETTINGS)
    ck.check("APP_VERSION" in settings_src, "设置页显示 APP_VERSION")
    ck.check(
        "APP_RELEASE_DATE" in settings_src,
        "设置页显示 APP_RELEASE_DATE",
        "设置页只写了版本号，缺更新日期",
    )

    # ---- 应用内更新日志 ----
    from campus_planner import changelog  # noqa: PLC0415

    latest = changelog.latest()
    ck.check(latest.version == version, "应用内更新日志首项版本号 == core.APP_VERSION",
             f"{latest.version} vs {version}")
    ck.check(latest.date == date, "应用内更新日志日期 == core.APP_RELEASE_DATE",
             f"{latest.date} vs {date}")
    ck.check(bool(latest.sections), "应用内更新日志有内容分类", latest.version)
    versions = [r.version for r in changelog.RELEASES]
    ck.check(len(versions) == len(set(versions)), "应用内更新日志没有重复版本",
             ", ".join(sorted({v for v in versions if versions.count(v) > 1})))
    ck.check(bool(latest.headline) and bool(latest.slogan),
             "应用内更新日志有标题与一句话说明")

    # ---- update log/*.txt ----
    txt = UPDATE_LOG_DIR / f"{tag}.txt"
    if ck.check(txt.is_file(), f"update log/{tag}.txt 存在", str(txt)):
        body = read(txt)
        head = body.splitlines()[:2]
        ck.check(
            bool(head) and version in head[0],
            f"update log/{tag}.txt 首行含版本号 {version}",
            head[0] if head else "(空文件)",
        )
        ck.check(
            len(head) > 1 and date in head[1],
            f"update log/{tag}.txt 第二行含更新日期 {date}",
            head[1] if len(head) > 1 else "(缺行)",
        )
        ck.check(len(body.strip()) > 200, f"update log/{tag}.txt 内容不是空壳")

    # ---- 安装脚本 / 协议 ----
    nsi = read(NSIS)
    ck.check(f'!define APP_VERSION "{version}"' in nsi, "nsi 的 APP_VERSION 宏一致")
    ck.check(f'!define APP_EXE "TonyDash学习终端-{tag}.exe"' in nsi, "nsi 的 APP_EXE 文件名一致")
    ck.check(f"TonyDash学习终端-{tag}-Setup.exe" in nsi, "nsi 的 OutFile 安装包名一致")
    ck.check(nsi.startswith("\ufeff"), "nsi 仍是 UTF-8 带 BOM（NSIS 读中文必需）",
             "BOM 丢了，makensis 会报 Bad text encoding")

    # 用户协议：正文真源是 campus_planner/eula.py（版本与日期从 core 取），
    # 这里核对**生成产物** installer/EULA.txt 是不是最新的。
    eula = read(EULA_TXT)
    ck.check(f"版本：{version}" in eula, "用户协议正文版本号一致")
    ck.check(f"更新日期：{date}" in eula, "用户协议正文更新日期一致",
             "重新生成协议：py installer/make_eula.py")
    ck.check(eula.startswith("\ufeff"), "EULA.txt 仍是 UTF-8 带 BOM（记事本中文不乱码）")
    ck.check(EULA_RTF.is_file(), "EULA.rtf 存在（NSIS 协议页读它）")
    try:
        from campus_planner import eula as eula_mod

        ck.check(
            "\n".join(eula_mod.lines()) + "\n" == eula.replace("\ufeff", "", 1),
            "EULA.txt 与协议正文一致（重新生成：py installer/make_eula.py）",
        )
    except Exception as exc:  # noqa: BLE001 - 检查器不该因导入失败而崩
        ck.fail("协议正文模块可导入", str(exc))

    # ---- 同步脚本自检 ----
    from installer import sync_version  # noqa: PLC0415

    # sync_version 会往 stdout 打印「版本一致：…」，这里吞掉，免得污染测试输出
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sync_ok = sync_version.sync(check=True) == 0
    ck.check(sync_ok, "installer/sync_version.py --check 通过")

    # ---- 文档 ----
    readme = read(ROOT / "README.md")
    success = read(ROOT / "success.md")
    ck.check(version in readme, "README 提到当前版本号")
    ck.check(date in readme, "README 提到当前更新日期")
    ck.check(version in success, "success.md 提到当前版本号")
    total = actual_test_count()
    ck.check(f"{total} 项测试" in readme, f"README 的测试数量与实际一致（{total} 项）")
    ck.check(f"{total} 项" in success, f"success.md 的测试数量与实际一致（{total} 项）")

    return version, date, tag


def check_artifacts(ck: Checker, tag: str) -> None:
    """检查 release/ 里的交付三件套。"""
    if not RELEASE_DIR.is_dir():
        ck.fail("release/ 目录存在", str(RELEASE_DIR))
        return
    folder = RELEASE_DIR / f"TonyDash学习终端-{tag}"
    ck.check(folder.is_dir(), f"release/TonyDash学习终端-{tag}/ 存在")
    exe = folder / f"TonyDash学习终端-{tag}.exe"
    ck.check(exe.is_file(), f"release 里能找到 exe：{exe.name}")
    ck.check((folder / "_internal").is_dir(), "exe 旁边的 _internal/ 存在（运行必需）")
    setup = RELEASE_DIR / f"TonyDash学习终端-{tag}-Setup.exe"
    ck.check(setup.is_file(), f"安装包存在：{setup.name}")
    if setup.is_file():
        ck.check(setup.stat().st_size > 5_000_000, "安装包体积正常（> 5 MB）",
                 f"{setup.stat().st_size} bytes")
    zip_path = RELEASE_DIR / f"TonyDash学习终端-{tag}.zip"
    ck.check(zip_path.is_file(), f"便携包存在：{zip_path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="发版一致性检查（只读，不修改任何文件）")
    parser.add_argument("--artifacts", action="store_true", help="额外检查 release/ 交付物")
    args = parser.parse_args()

    ck = Checker()
    version, date, tag = check_source(ck)
    if args.artifacts:
        check_artifacts(ck, tag)

    print(f"当前版本：{version}（{date}）  版本后缀：{tag}")
    print("-" * 60)
    for note in ck.notes:
        print(note)
    if ck.problems:
        print("-" * 60)
        for problem in ck.problems:
            print(problem)
        print(f"\n共 {len(ck.problems)} 处不一致，请修正后重跑。")
        return 1
    print("-" * 60)
    print("全部一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
