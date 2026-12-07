"""把仓库里的 Markdown 渲染成便于阅读的 HTML（纯标准库，无第三方依赖）。

用法：
    python tools/build_docs_html.py            # 生成全部
    python tools/build_docs_html.py --check    # 只检查哪些文件会变

产物：docs/html/*.html + docs/html/index.html
"""
from __future__ import annotations

import argparse
import html
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = DOCS / "html"

# ---------------------------------------------------------------- Markdown


# ---- 跨文档链接改写 ------------------------------------------------
# Markdown 源里的互链写的是 .md（如 ``[settings-checklist.md](settings-checklist.md)``），
# 直接渲染成网页就是死链。要把它映射到生成的 html 文件名。
MD_LINK_TO_HTML = {
    "settings-checklist.md": "settings-checklist.html",
    "next-steps-ideas.md": "next-steps.html",
    "beta-1.6-plan.md": "beta-1.6-plan.html",
    "td-new-version-skill.md": "td-new-version.html",
    "development-policy.md": "development-policy.html",
    "roadmap-2026-11.md": "roadmap-2026-11.html",
    "research-2026-11.md": "research-2026-11.html",
    "audit-2026-12.md": "audit-2026-12.html",
    "README.md": "readme.html",
    "success.md": "success.html",
}


def _rewrite_href(href: str) -> str:
    """把 ``docs/xxx.md`` / ``xxx.md`` 改写成对应的 html 文件名。

    路径里带目录前缀的（``docs/settings-checklist.md``）也认 —— 只取最后一段。
    ``#锚点`` 原样保留；不是 md 的链接（http、相对图片路径）不动。
    """
    if not href or href.startswith(("#", "http://", "https://", "mailto:")):
        return href
    path, sep, anchor = href.partition("#")
    norm = path.replace("\\", "/")
    name = norm.rsplit("/", 1)[-1]
    # 已经是 docs/html/xxx.html 的，网页版就在 docs/html/ 下，直接取文件名
    if norm.startswith("docs/html/") and name.endswith(".html"):
        return name + (("#" + anchor) if sep else "")
    target = MD_LINK_TO_HTML.get(name)
    if target is None:
        return href
    return target + (("#" + anchor) if sep else "")


def _inline(text: str) -> str:
    """行内语法：代码 → 图片 → 链接 → 粗体 → 斜体。"""
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "`":
            j = text.find("`", i + 1)
            if j == -1:
                out.append(html.escape(text[i:]))
                break
            out.append(f"<code>{html.escape(text[i + 1:j])}</code>")
            i = j + 1
            continue
        if ch == "!" and i + 1 < n and text[i + 1] == "[":
            m = re.match(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", text[i:])
            if m:
                out.append(
                    f'<img src="{html.escape(m.group(2))}" alt="{html.escape(m.group(1))}" />')
                i += m.end()
                continue
        if ch == "[":
            m = re.match(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", text[i:])
            if m:
                href = _rewrite_href(m.group(2))
                out.append(
                    f'<a href="{html.escape(href)}">{_inline(m.group(1))}</a>')
                i += m.end()
                continue
        if ch == "*":
            if text.startswith("**", i):
                j = text.find("**", i + 2)
                if j != -1:
                    out.append(f"<strong>{_inline(text[i + 2:j])}</strong>")
                    i = j + 2
                    continue
            j = text.find("*", i + 1)
            if j != -1 and j > i + 1:
                out.append(f"<em>{_inline(text[i + 1:j])}</em>")
                i = j + 1
                continue
        if ch == "&":
            out.append("&amp;")
            i += 1
            continue
        if ch == "<":
            out.append("&lt;")
            i += 1
            continue
        if ch == ">":
            out.append("&gt;")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _table(lines: list[str]) -> str:
    """表格：第二行是分隔行（---）。"""
    def cells(row: str) -> list[str]:
        row = row.strip()
        if row.startswith("|"):
            row = row[1:]
        if row.endswith("|"):
            row = row[:-1]
        # 按**未转义**的竖线切分：单元格里的 \| 要保留成竖线本身。
        parts = re.split(r"(?<!\\)\|", row)
        return [c.strip().replace("\\|", "|") for c in parts]

    head = cells(lines[0])
    align = []
    for c in cells(lines[1]):
        c = c.strip()
        if c.startswith(":") and c.endswith(":"):
            align.append("center")
        elif c.endswith(":"):
            align.append("right")
        else:
            align.append("left")
    rows = [cells(l) for l in lines[2:]]

    th = "".join(
        f'<th style="text-align:{align[i] if i < len(align) else "left"}">'
        f"{_inline(c)}</th>" for i, c in enumerate(head))
    body = []
    for r in rows:
        tds = "".join(
            f'<td style="text-align:{align[i] if i < len(align) else "left"}">'
            f"{_inline(c)}</td>" for i, c in enumerate(r))
        body.append(f"<tr>{tds}</tr>")
    return ("<div class=\"table-wrap\"><table><thead><tr>"
            f"{th}</tr></thead><tbody>{''.join(body)}</tbody></table></div>")


def _render_list(lines: list[str]) -> str:
    """把一组列表行渲染成 HTML 列表。

    支持：有序/无序、缩进嵌套、续行、条目内的围栏代码块。
    """
    root_ordered = bool(re.match(r"^\s*\d+\.\s", lines[0]))
    out: list[str] = []
    stack: list[tuple[int, bool, list[str]]] = []  # (indent, ordered, items)
    i = 0
    n = len(lines)

    def close_to(indent: int) -> None:
        while stack and stack[-1][0] >= indent:
            ind, ordered, items = stack.pop()
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")

    while i < n:
        line = lines[i]
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", line)
        if not m:
            i += 1
            continue
        indent = len(m.group(1).replace("\t", "    "))
        ordered = bool(re.match(r"\d+\.", m.group(2)))
        content = m.group(3)
        i += 1

        # 收集这个条目的全部续行 / 嵌套内容
        body: list[str] = []
        while i < n:
            l2 = lines[i]
            if not l2.strip():
                k = i + 1
                while k < n and not lines[k].strip():
                    k += 1
                if k < n and re.match(r"^\s*([-*+]|\d+\.)\s+", lines[k]) and \
                        len(lines[k]) - len(lines[k].lstrip()) >= indent:
                    i = k
                    continue
                break
            ind2 = len(l2) - len(l2.lstrip())
            if re.match(r"^\s*([-*+]|\d+\.)\s+", l2):
                if ind2 >= indent:
                    break
                break
            if ind2 > indent or l2.startswith(" " * (indent + 3)):
                body.append(l2.strip())
                i += 1
                continue
            break

        # 条目内容里的围栏代码块
        html_body = ""
        fence = None
        for bl in body:
            if fence is None and bl.startswith("```"):
                fence = bl[3:].strip()
                html_body += f'<pre><code class="language-{html.escape(fence)}">'
                continue
            if fence is not None:
                if bl.startswith("```"):
                    html_body += "</code></pre>"
                    fence = None
                else:
                    html_body += html.escape(bl) + "\n"
                continue
            html_body += _inline(bl) + " "
        if fence is not None:
            html_body += "</code></pre>"

        close_to(indent)
        if not stack:
            stack.append((indent, ordered, []))
        elif stack[-1][0] < indent:
            stack.append((indent, ordered, []))
        item_html = f"<li>{_inline(content)}"
        if html_body.strip():
            item_html += "<br>" + html_body.strip()
        item_html += "</li>"
        stack[-1][2].append(item_html)

    close_to(-1)
    return "\n".join(out)


def md_to_html(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]

        # 代码块
        if line.startswith("```"):
            lang = line[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(buf))}</code></pre>")
            continue

        # 表格
        if (line.strip().startswith("|") and i + 1 < n
                and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1])):
            buf = [line, lines[i + 1]]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                buf.append(lines[i])
                i += 1
            out.append(_table(buf))
            continue

        # 分隔线
        if re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", line):
            out.append("<hr />")
            i += 1
            continue

        # 标题
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            body = m.group(2).strip()
            slug = re.sub(r"[^\w一-鿿]+", "-", body).strip("-").lower() or "h"
            out.append(f'<h{level} id="{slug}">{_inline(body)}</h{level}>')
            i += 1
            continue

        # 引用
        if line.startswith(">"):
            buf = []
            while i < n and lines[i].startswith(">"):
                buf.append(lines[i].lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{_inline(' '.join(buf))}</p></blockquote>")
            continue

        # 列表（支持嵌套、续行、条目内代码块）
        if re.match(r"^\s*([-*+]|\d+\.)\s+", line):
            buf = [lines[i]]
            j = i + 1
            while j < n:
                l2 = lines[j]
                if not l2.strip():
                    k = j + 1
                    while k < n and not lines[k].strip():
                        k += 1
                    if k < n and re.match(r"^\s*([-*+]|\d+\.)\s+", lines[k]):
                        buf.extend(lines[j:k])
                        j = k
                        continue
                    break
                if re.match(r"^\s*([-*+]|\d+\.)\s+", l2):
                    buf.append(l2)
                    j += 1
                    continue
                if l2.startswith((" ", "\t")):
                    buf.append(l2)
                    j += 1
                    continue
                break
            out.append(_render_list(buf))
            i = j
            continue

        # 空行
        if not line.strip():
            i += 1
            continue

        # 段落（连续非空行合并）
        buf = [line]
        i += 1
        while i < n and lines[i].strip() and not re.match(
                r"^\s*(#{1,6}\s|[-*+]\s|\d+\.\s|>|\||```)", lines[i]):
            buf.append(lines[i])
            i += 1
        out.append(f"<p>{_inline(' '.join(x.strip() for x in buf))}</p>")

    return "\n".join(out)


# ---------------------------------------------------------------- 页面外壳

CSS = """
:root {
  --bg: #f6f8fc;
  --panel: #ffffff;
  --ink: #1b1d22;
  --ink-soft: #55595f;
  --ink-faint: #8a8f98;
  --line: #e3e7ef;
  --accent: #0a6cff;
  --accent-soft: #e8f1ff;
  --code-bg: #f2f4f8;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #14161c;
    --panel: #1b1e26;
    --ink: #e8eaf0;
    --ink-soft: #a8adb8;
    --ink-faint: #767c88;
    --line: #2a2f3a;
    --accent: #5aa2ff;
    --accent-soft: #1d2b42;
    --code-bg: #232833;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.75 -apple-system, "Segoe UI", "Microsoft YaHei UI",
        "PingFang SC", "Hiragino Sans GB", sans-serif;
}
.wrap { max-width: 960px; margin: 0 auto; padding: 40px 24px 96px; }
header.top {
  border-bottom: 1px solid var(--line);
  background: var(--panel);
  padding: 18px 24px;
  position: sticky; top: 0; z-index: 10;
}
header.top .inner {
  max-width: 960px; margin: 0 auto;
  display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
}
header.top .brand { font-weight: 700; letter-spacing: .2px; }
header.top nav { margin-left: auto; display: flex; gap: 6px; flex-wrap: wrap; }
header.top nav a {
  color: var(--ink-soft); text-decoration: none; font-size: 14px;
  padding: 6px 10px; border-radius: 8px;
}
header.top nav a:hover { background: var(--accent-soft); color: var(--accent); }
h1, h2, h3, h4 { line-height: 1.35; margin: 1.8em 0 .6em; }
h1 { font-size: 1.9em; margin-top: .2em; }
h2 {
  font-size: 1.35em; padding-bottom: .3em;
  border-bottom: 1px solid var(--line);
}
h3 { font-size: 1.1em; }
p { margin: .9em 0; }
a { color: var(--accent); }
ul, ol { padding-left: 1.4em; }
li { margin: .35em 0; }
code {
  background: var(--code-bg); padding: .12em .4em;
  border-radius: 5px; font-size: .88em;
  font-family: "Cascadia Mono", Consolas, monospace;
}
pre {
  background: var(--code-bg); border: 1px solid var(--line);
  border-radius: 10px; padding: 14px 16px; overflow-x: auto;
}
pre code { background: none; padding: 0; font-size: .86em; line-height: 1.6; }
blockquote {
  margin: 1em 0; padding: .6em 1em;
  border-left: 4px solid var(--accent);
  background: var(--accent-soft); border-radius: 0 8px 8px 0;
}
blockquote p { margin: .2em 0; }
hr { border: 0; border-top: 1px solid var(--line); margin: 2em 0; }
.table-wrap { overflow-x: auto; margin: 1.2em 0; }
table {
  border-collapse: collapse; width: 100%; font-size: .94em;
  background: var(--panel);
}
th, td {
  border: 1px solid var(--line); padding: 8px 11px;
  text-align: left; vertical-align: top;
}
th { background: var(--accent-soft); font-weight: 600; }
tr:nth-child(even) td { background: color-mix(in srgb, var(--bg) 55%, transparent); }
img { max-width: 100%; border-radius: 8px; }
.meta { color: var(--ink-faint); font-size: 14px; margin-top: 8px; }
.card {
  background: var(--panel); border: 1px solid var(--line);
  border-radius: 12px; padding: 18px 20px; margin: 14px 0;
}
.grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.badge {
  display: inline-block; padding: 2px 8px; border-radius: 999px;
  font-size: 12px; font-weight: 600; background: var(--accent-soft);
  color: var(--accent);
}
.tag-missing { background: #fff1e6; color: #b45309; }
.tag-have { background: #e8f7ee; color: #147a43; }
@media (prefers-color-scheme: dark) {
  .tag-missing { background: #3a2a17; color: #f0b259; }
  .tag-have { background: #16351f; color: #4ade80; }
}
.nav-toc {
  background: var(--panel); border: 1px solid var(--line);
  border-radius: 12px; padding: 14px 18px; margin: 18px 0 26px;
}
.chk { display: grid; gap: 10px; }
.chk-item {
  background: var(--panel); border: 1px solid var(--line);
  border-radius: 10px; padding: 13px 16px;
}
.chk-item h4 {
  margin: 0 0 5px; font-size: 1em;
  display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
}
.chk-item p { margin: .2em 0 0; color: var(--ink-soft); font-size: 14px; }
.chk-item ul { margin: .4em 0 0; font-size: 14px; }
.st {
  font-size: 12px; font-weight: 600; padding: 2px 9px;
  border-radius: 999px; white-space: nowrap;
}
.st-have { background: #e8f7ee; color: #147a43; }
.st-part { background: #fff4e0; color: #9a5b00; }
.st-no   { background: #fdecec; color: #a4262c; }
.st-skip { background: #eceff4; color: #5b6472; }
.idea {
  background: var(--panel); border: 1px solid var(--line);
  border-left: 4px solid var(--accent);
  border-radius: 0 10px 10px 0; padding: 14px 18px; margin: 12px 0;
}
.idea h4 { margin: 0 0 6px; font-size: 1.02em; }
.idea p { margin: .3em 0; color: var(--ink-soft); }
.idea .shape { color: var(--ink); }
.kv { color: var(--ink-faint); font-size: 13px; }
@media (prefers-color-scheme: dark) {
  .st-have { background: #16351f; color: #4ade80; }
  .st-part { background: #3a2f17; color: #f0b259; }
  .st-no   { background: #3d1f21; color: #fca5a5; }
  .st-skip { background: #262b33; color: #9aa3b0; }
}
.nav-toc summary { cursor: pointer; font-weight: 600; }
.nav-toc ol { margin: .6em 0 0; }
footer {
  margin-top: 60px; padding-top: 18px; border-top: 1px solid var(--line);
  color: var(--ink-faint); font-size: 14px;
}
"""

INDEX_CSS = CSS + """
.tiles { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
.tile {
  background: var(--panel); border: 1px solid var(--line);
  border-radius: 14px; padding: 20px 22px; text-decoration: none;
  color: inherit; display: block; transition: .15s;
}
.tile:hover { border-color: var(--accent); transform: translateY(-2px); }
.tile h3 { margin: 0 0 6px; font-size: 1.08em; }
.tile p { margin: 0; color: var(--ink-soft); font-size: 14px; }
.toc-h { font-size: 13px; letter-spacing: .08em; text-transform: uppercase;
         color: var(--ink-faint); margin: 26px 0 10px; }
"""


def page(title: str, body: str, nav: str, extra_css: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)}</title>
<style>{extra_css or CSS}</style>
</head>
<body>
<header class="top"><div class="inner">
  <span class="brand">TonyDash 学习终端</span>
  <nav>{nav}</nav>
</div></header>
<main class="wrap">
{body}
<footer>由 <code>tools/build_docs_html.py</code> 从 Markdown 自动生成 · 源码为准</footer>
</main>
</body>
</html>
"""


NAV_ITEMS = [
    ("index.html", "首页"),
    ("settings-checklist.html", "设置页清单"),
    ("next-steps.html", "后续开发思路"),
    ("beta-1.6-plan.html", "Beta 1.6 计划"),
    ("td-new-version.html", "发版收尾技能"),
    ("development-policy.html", "开发约定"),
    ("roadmap-2026-11.html", "现状与计划"),
    ("research-2026-11.html", "竞品调研"),
    ("audit-2026-12.html", "审计报告"),
    ("readme.html", "README"),
    ("success.html", "发布手册"),
]

def nav_html(current: str) -> str:
    out = []
    for href, label in NAV_ITEMS:
        mark = ' aria-current="page"' if href == current else ""
        out.append(f'<a href="{href}"{mark}>{html.escape(label)}</a>')
    return "".join(out)


def toc(body_html: str) -> str:
    hs = re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body_html, re.S)
    if not hs:
        return ""
    items = "".join(
        f'<li><a href="#{slug}">{re.sub(r"<[^>]+>", "", t)}</a></li>'
        for _, slug, t in hs)
    return ('<details class="nav-toc"><summary>本页目录</summary>'
            f"<ol>{items}</ol></details>")


# ---------------------------------------------------------------- 主流程

SOURCES = [
    ("docs/settings-checklist.md", "settings-checklist.html", "学习软件设置页内容清单"),
    ("docs/next-steps-ideas.md", "next-steps.html", "后续开发思路：功能形态与体验"),
    ("docs/beta-1.6-plan.md", "beta-1.6-plan.html", "Beta 1.6 开发计划：功能形态与体验"),
    ("docs/td-new-version-skill.md", "td-new-version.html", "TD-new-version 技能说明：发版收尾流程"),
    ("docs/development-policy.md", "development-policy.html", "开发约定"),
    ("docs/roadmap-2026-11.md", "roadmap-2026-11.html", "现状报告与未来开发计划"),
    ("docs/research-2026-11.md", "research-2026-11.html", "大学生学习软件调研报告"),
    ("docs/audit-2026-12.md", "audit-2026-12.html", "全量代码审计报告"),
    ("README.md", "readme.html", "项目说明"),
    ("success.md", "success.html", "发布手册"),
]


def build() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    written = []

    for src, out_name, title in SOURCES:
        src_path = ROOT / src
        if not src_path.is_file():
            print(f"SKIP {src}（不存在）")
            continue
        body = md_to_html(src_path.read_text(encoding="utf-8"))
        body = toc(body) + body
        page_html = page(f"{title} · TonyDash 学习终端", body, nav_html(out_name))
        (OUT / out_name).write_text(page_html, encoding="utf-8")
        written.append((out_name, title, src))
        print(f"OK   {out_name}  <- {src}")

    # 额外页面（由单独的脚本生成后放进来）
    for extra in ("settings-checklist.html", "next-steps.html"):
        p = OUT / extra
        if p.is_file() and not (ROOT / "docs" / (
                "settings-checklist.md" if "settings" in extra
                else "next-steps-ideas.md")).is_file():
            # 老版本地手写页面：重新套壳，保证导航一致
            raw = p.read_text(encoding="utf-8")
            m2 = re.search(r"<main class=\"wrap\">(.*)</main>", raw, re.S)
            inner = m2.group(1) if m2 else raw
            inner = re.sub(r"<footer>.*?</footer>", "", inner, flags=re.S)
            title = "设置页清单" if "settings" in extra else "后续开发思路"
            p.write_text(page(f"{title} · TonyDash 学习终端", inner,
                              nav_html(extra), INDEX_CSS),
                         encoding="utf-8")
            print(f"OK   {extra}（重新套壳）")
            written.append((extra, title, "(手写)"))

    # 首页
    tiles = "".join(
        f'<a class="tile" href="{href}"><h3>{html.escape(title)}</h3>'
        f'<p>{html.escape(src)}</p></a>'
        for href, title, src in written if href != "index.html")
    index_body = f"""
<h1>TonyDash 学习终端 · 文档中心</h1>
<p class="meta">全部内容由仓库 Markdown 自动渲染，方便直接阅读与分享。</p>
<div class="toc-h">文档</div>
<div class="tiles">{tiles}</div>
"""
    (OUT / "index.html").write_text(
        page("文档中心 · TonyDash 学习终端", index_body,
             nav_html("index.html"), INDEX_CSS), encoding="utf-8")
    print("OK   index.html")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只列出将生成的文件")
    args = ap.parse_args()
    if args.check:
        for _, out_name, src in SOURCES:
            print(f"{out_name}  <-  {src}")
        return 0
    return build()


if __name__ == "__main__":
    sys.exit(main())
