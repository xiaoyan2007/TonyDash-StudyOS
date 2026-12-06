# -*- coding: utf-8 -*-
"""PDF 文本路径：课名被上一门课的字段尾巴污染（_strip_name 未按 '/' 切最后一段）。"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser as P

text = ("星期一\n高等数学(1-2节)/教师:王老师/场地:教学楼A201/1-16周\n"
        "大学英语(3-4节)/教师:李老师/场地:教学楼B102/1-16周\n"
        "星期三\n体育(5-6节)/教师:张老师/场地:操场/1-16周\n")
sq = P._squash(text)
print("squashed:", sq)
print()
for c in P._split_courses(sq, 1, source="pdf"):
    print(f"  name={c.name!r} day={c.day} {c.start}-{c.end} teacher={c.teacher!r} loc={c.location!r} weeks_text={c.weeks_text!r}")

print()
print("--- _strip_name 逐段分析 ---")
marks = [(m.start(), m.end()) for m in P._RE_PERIOD_RANGE.finditer(sq)]
print("marks:", marks)
head = sq[marks[0][1]:marks[1][0]]
print("head(第2门课之前)=", repr(head))
print("P._strip_name(head) =", repr(P._strip_name(head)))
print("按 '/' 简单切最后一段 =", repr([p for p in head.split('/') if p][-1]))
