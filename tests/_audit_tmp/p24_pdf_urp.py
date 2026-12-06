# -*- coding: utf-8 -*-
"""Probe 24: 真实 URP 版式的文字型 PDF（课名在节次括号之前，字段用 / 分隔）"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
import fitz

def make_urp(path, lines):
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)
    y = 80
    for line in lines:
        page.insert_text((30, y), line, fontsize=10, fontname="china-s")
        y += 30
    doc.save(str(path)); doc.close()

p = TMP / "urp.pdf"
make_urp(p, [
    "星期一",
    "高等数学(1-2节)/教师:王老师/场地:教学楼A201/1-16周",
    "大学英语(3-4节)/教师:李老师/场地:教学楼B102/1-16周",
    "星期三",
    "体育(5-6节)/教师:张老师/场地:操场/1-16周",
])
d = fitz.open(str(p)); print("文本层:", repr(d[0].get_text())); d.close()
r = pdf_parser.parse_pdf(p)
print("warnings:", r.warnings)
print("meta:", r.meta)
for c in r.courses:
    print(f"  name={c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")
