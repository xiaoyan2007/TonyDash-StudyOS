# -*- coding: utf-8 -*-
"""Probe 23: 按 pdf_parser 的目标版式（星期=行，课程横向排列）重建 PDF，验证文字型 PDF 路径。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
import fitz

def make_row_pdf(path, days):
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)
    y = 80
    for label, blocks in days:
        page.insert_text((30, y), label, fontsize=12, fontname="china-s")
        x = 90
        for text in blocks:
            page.insert_text((x, y), text, fontsize=10, fontname="china-s")
            x += 110
        y += 70
    doc.save(str(path)); doc.close()

days = [
    ("星期一", ["(1-2节)", "高等数学", "教师:王老师", "场地:教学楼A201", "1-16周"]),
    ("星期三", ["(3-4节)", "大学英语", "教师:李老师", "场地:教学楼B102", "1-16周"]),
    ("星期五", ["(5-6节)", "体育", "教师:张老师", "场地:操场", "1-16周"]),
]
p = TMP / "rows.pdf"
make_row_pdf(p, days)
d = fitz.open(str(p)); print("文本层:", repr(d[0].get_text())); d.close()
r = pdf_parser.parse_pdf(p)
print("warnings:", r.warnings)
print("meta:", r.meta)
for c in r.courses:
    print(f"  name={c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")
