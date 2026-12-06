# -*- coding: utf-8 -*-
"""Probe 21: 修正 PDF 生成方式（中文字体 + 括号节次），验证文字型 PDF 路径是否可用；
   并对比表头「星期一」与「周一」的差异。"""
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

body = ["(1-2节)高等数学 王老师 场地:教学楼A201 1-16周",
        "(3-4节)大学英语 李老师 场地:教学楼B102 1-16周"]
for header in ("星期一", "周一", "Mon"):
    p = TMP / f"pdfh_{header}.pdf"
    make_pdf(p, [header] + body)
    r = pdf_parser.parse_pdf(p)
    print(f"--- 表头={header} ---")
    print("   warnings:", r.warnings)
    for c in r.courses:
        print(f"   {c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")
    print()
