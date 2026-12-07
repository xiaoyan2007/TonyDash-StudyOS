"""Generate the EULA text and the RTF copy used by the NSIS license page.

**协议正文在哪儿**

正文只写在 ``campus_planner/eula.py`` 里 —— 那是唯一真源，安装包协议页
（本文生成的 ``EULA.txt`` / ``EULA.rtf``）与软件内「用户协议」弹窗读的是
同一份文本。协议里的「版本：」「更新日期：」两行在调用时从 ``core`` 取，
**不需要再手工同步**。

用法::

    py installer/make_eula.py            # 重新生成 EULA.txt / EULA.rtf
    py installer/make_eula.py --check    # 只检查产物是否与正文一致（CI / 测试用）
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_planner import eula  # noqa: E402

BS = chr(92)

TXT_PATH = Path(__file__).resolve().parent / "EULA.txt"
RTF_PATH = Path(__file__).resolve().parent / "EULA.rtf"


def esc(value: str) -> str:
    out = []
    for ch in value:
        code = ord(ch)
        if ch == BS:
            out.append(BS + BS)
        elif ch == "{":
            out.append(BS + "{")
        elif ch == "}":
            out.append(BS + "}")
        elif ch == "\n":
            out.append(BS + "par\n")
        elif ch == "\t":
            out.append(BS + "tab ")
        elif code < 128:
            out.append(ch)
        else:
            signed = code if code <= 32767 else code - 65536
            out.append(BS + f"u{signed}?")
    return "".join(out)


def build_rtf(text: str) -> str:
    body = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            body.append(BS + "par")
        elif stripped.startswith("TonyDash学习终端 用户协议"):
            body.append(
                BS + "pard" + BS + "qc" + BS + "b" + BS + "fs32 "
                + esc(line) + BS + "b0" + BS + "par"
            )
        elif stripped.startswith("版本：") or stripped.startswith("更新日期："):
            body.append(
                BS + "pard" + BS + "qc" + BS + "fs18" + BS + "cf1 "
                + esc(line) + BS + "cf0" + BS + "par"
            )
        elif _is_heading(stripped):
            body.append(
                BS + "pard" + BS + "sa60" + BS + "sb120" + BS + "b" + BS + "fs22 "
                + esc(line) + BS + "b0" + BS + "par"
            )
        elif _is_item(stripped):
            body.append(
                BS + "pard" + BS + "fi-180" + BS + "li360" + BS + "sa60" + BS + "fs20 "
                + esc(line) + BS + "par"
            )
        elif stripped.startswith("安装并继续使用"):
            body.append(
                BS + "pard" + BS + "sa120" + BS + "sb180" + BS + "b" + BS + "fs20 "
                + esc(line) + BS + "b0" + BS + "par"
            )
        else:
            body.append(BS + "pard" + BS + "sa80" + BS + "fs20 " + esc(line) + BS + "par")
    head = (
        "{" + BS + "rtf1" + BS + "ansi" + BS + "ansicpg936" + BS + "deff0"
        "{" + BS + "fonttbl{" + BS + "f0" + BS + "fnil" + BS + "fcharset134 Microsoft YaHei;}}"
        "{" + BS + "colortbl;" + BS + "red95" + BS + "green95" + BS + "blue102;}"
        + BS + "viewkind4" + BS + "uc1 "
    )
    return head + "".join(body) + "}"


def _is_heading(line: str) -> bool:
    """章节标题 —— 「一、」「二、」… 到「十、」。"""
    return len(line) > 1 and line[0] in "一二三四五六七八九十" and line[1] == "、"


def _is_item(line: str) -> bool:
    """条款 —— ``1.`` 开头（协议里最多两位数）。"""
    head = line.split(" ", 1)[0]
    return head[:-1].isdigit() and head.endswith(".") and len(head) <= 3


def render() -> tuple[str, str]:
    """返回 (EULA.txt 内容, EULA.rtf 内容)。

    两者都用 LF 换行（``EULA.rtf`` 本身不含换行）—— 与仓库里其它文本文件
    一致，git 里不会因为换行符差异显示成全量改动。
    """
    text = "\n".join(eula.lines()) + "\n"
    return text, build_rtf(text)


def main() -> int:
    text, rtf = render()
    if "--check" in sys.argv[1:]:
        problems = []
        for path, content, mode in (
            (TXT_PATH, text, "utf-8-sig"),
            (RTF_PATH, rtf, "ascii"),
        ):
            try:
                # newline="" 保留原始换行符，否则 Windows 上读回会被统一成 \n。
                actual = path.read_text(encoding=mode, newline="")
            except (OSError, UnicodeDecodeError) as exc:
                problems.append(f"{path.name} 读不出来：{exc}")
                continue
            if actual != content:
                problems.append(f"{path.name} 与协议正文不一致，重新生成")
        if problems:
            print("以下文件与协议正文对不上：")
            for item in problems:
                print(f"  - {item}")
            print(f"请运行：py {Path(__file__).relative_to(ROOT)}")
            return 1
        print(f"协议产物与正文一致：{eula.version()} / {eula.updated()}")
        return 0
    TXT_PATH.write_text(text, encoding="utf-8-sig", newline="")
    RTF_PATH.write_text(rtf, encoding="ascii", newline="")
    print("EULA.txt", TXT_PATH.stat().st_size, "bytes")
    print("EULA.rtf", RTF_PATH.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
