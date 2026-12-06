# -*- coding: utf-8 -*-
"""Probe 22: 构造「网格式」教务 PDF（表头一行、每列一门课），验证文字型 PDF 路径。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
import fitz

def make_grid_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)   # A4 横向
    heads = ["星期一", "星期二", "星期三", "星期四", "星期五"]
    cols = [(60 + 150 * i) for i in range(5)]
    for x, h in zip(cols, heads):
        page.insert_text((x, 60), h, fontsize=12, fontname="china-s")
    rows = [
        [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10)],
    ]
    for x, (a, b) in zip(cols, [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10)]):
        y = 120
        page.insert_text((x, y), f"({a}-{b}节)", fontsize=10, fontname="china-s")
        y += 16
        page.insert_text((x, y), "高等数学", fontsize=10, fontname="china-s")
        y += 16
        page.insert_text((x, y), "王老师", fontsize=10, fontname="china-s")
        y += 16
        page.insert_text((x, y), "场地:教学楼A201", fontsize=10, fontname="china-s")
        y += 16
        page.insert_text((x, y), "1-16周", fontsize=10, fontname="china-s")
    doc.save(str(path)); doc.close()

p = TMP / "grid_real.pdf"
make_grid_pdf(p)
d = fitz.open(str(p)); print("文本层:", repr(d[0].get_text())); d.close()
r = pdf_parser.parse_pdf(p)
print("warnings:", r.warnings)
print("meta:", r.meta)
for c in r.courses:
    print(f"  {c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} mode={c.mode} weeks={c.week_list} issues={c.issues}")
