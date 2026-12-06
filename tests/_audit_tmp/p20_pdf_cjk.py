# -*- coding: utf-8 -*-
"""Probe 20: 用可用的中文字体重建 PDF（PyMuPDF 内置 china-s），重测文字型 PDF 路径。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

def make_pdf(path, lines, fontname="china-s"):
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=12, fontname=fontname)
        y += 26
    doc.save(str(path)); doc.close()

p = TMP / "cjk.pdf"
make_pdf(p, ["星期一  1-2节 高等数学 王老师 教学楼A201 1-16周",
             "星期二  3-4节 大学英语 李老师 教学楼B102 1-16周",
             "星期三  5-6节 体育 张老师 操场 1-16周"])
import fitz
d = fitz.open(str(p)); print("   文本层:", repr(d[0].get_text())); d.close()

r = pdf_parser.parse_pdf(p)
print("   warnings:", r.warnings)
print("   meta:", r.meta)
for c in r.courses:
    print(f"   {c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")
