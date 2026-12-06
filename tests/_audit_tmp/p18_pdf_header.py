# -*- coding: utf-8 -*-
"""Probe 18: PDF 表头用「星期一」时文本路径能否解析出课程；用「周一」时是否完全失效。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

def make_pdf(path, lines):
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=12)
        y += 24
    doc.save(str(path)); doc.close()

for label, header in (("星期一", "星期一"), ("周一", "周一")):
    p = TMP / f"hdr_{label}.pdf"
    make_pdf(p, [header, "1-2节 高等数学 王老师 教学楼A201 1-16周",
                 "3-4节 大学英语 李老师 教学楼B102 1-16周"])
    r = pdf_parser.parse_pdf(p)
    print(f"--- 表头={label} ---")
    print("   warnings:", r.warnings)
    print("   courses:", [(c.name, c.day, c.start, c.end, c.teacher, c.location, c.mode, c.week_list) for c in r.courses])
    print()
