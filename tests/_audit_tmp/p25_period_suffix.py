# -*- coding: utf-8 -*-
"""Probe 25: 课表格子（网格）里「节次」列写 '1-2'（缺『节』字）时整行是否被丢弃；
   对比文本矩阵路径。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, text_parser, fields

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. CSV 课表格子：节次列 '1-2'（无节字） ===")
p = TMP / "grid_nosuffix.csv"
p.write_text("周一,周二,周三,周四,周五\n1-2,高数,英语,体育,思政\n3-4,数学,写作,音乐,美术\n",
             encoding="utf-8")
r = tabular.parse_file(p)
print("   warnings:", r.warnings)
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r.courses])

print()
print("=== B. 同样内容但节次列带『节』字 ===")
p2 = TMP / "grid_withsuffix.csv"
p2.write_text("周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n3-4节,数学,写作,音乐,美术\n",
              encoding="utf-8")
r2 = tabular.parse_file(p2)
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r2.courses])

print()
print("=== C. 文本矩阵路径：行首 '1-2'（无节字） ===")
r3 = text_parser.parse_text("周一\t周二\t周三\t周四\t周五\n1-2\t高数\t英语\t体育\t思政\n")
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r3.courses])

print()
print("=== D. 表格（长表）路径：节次列 '1-2'（无节字） ===")
p4 = TMP / "tbl_nosuffix.csv"
p4.write_text("课程名称,星期,节次,周次\n高数,周一,1-2,1-16周\n英语,周二,3-4,1-16周\n", encoding="utf-8")
r4 = tabular.parse_file(p4)
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r4.courses])

print()
print("=== E. extract_periods 对各种写法 ===")
for s in ["1-2", "1-2节", "第1-2节", "1-2小节", "1", "1节", "第1节"]:
    print(f"   {s!r} -> {fields.extract_periods(s)}")
