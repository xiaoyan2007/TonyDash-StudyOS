# -*- coding: utf-8 -*-
"""Probe 17: 文字型 PDF（字符数 > 40）走文本路径是否正常；
   以及字符数 < 40 的文字型 PDF 被强制转 OCR 的边界。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser, api

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

def make_pdf(path, lines):
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=12)
        y += 24
    doc.save(str(path))
    doc.close()

long_lines = [
    "周一 1-2节 高等数学 王老师 教学楼A201 1-16周",
    "周二 3-4节 大学英语 李老师 教学楼B102 1-16周",
    "周三 5-6节 体育 张老师 操场 1-16周",
]
p1 = TMP / "text_layer_long.pdf"
make_pdf(p1, long_lines)
r = pdf_parser.parse_pdf(p1)
print("=== 文字型 PDF（字符数>40）走文本路径 ===")
print("   warnings:", r.warnings)
print("   meta:", r.meta)
for c in r.courses:
    print(f"   {c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")

p2 = TMP / "text_layer_short.pdf"
make_pdf(p2, ["周一 1-2节 高数 王老师 1-16周"])
r2 = pdf_parser.parse_pdf(p2)
print()
print("=== 文字型 PDF（字符数<40，被判为扫描件）===")
print("   warnings:", r2.warnings)
print("   meta:", r2.meta)
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r2.courses])

print()
print("=== parse_pdf 是否接受 total 参数？ ===")
try:
    pdf_parser.parse_pdf(p1, total=20)
    print("   接受")
except TypeError as exc:
    print("   TypeError:", exc)
