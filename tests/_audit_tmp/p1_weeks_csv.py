# -*- coding: utf-8 -*-
"""Probe 1: CSV/tabular 周次列 "、" 分隔符被吞 + total 参数被忽略。"""
import sys, io, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, tabular, weeks as w

TMP = os.path.dirname(os.path.abspath(__file__))

def show(tag, res):
    print("---", tag)
    for c in res.courses:
        print(f"  name={c.name!r} day={c.day} start={c.start} end={c.end} "
              f"mode={c.mode!r} weeks_text={c.weeks_text!r} parity={c.parity!r} "
              f"week_list={c.week_list} issues={c.issues}")
    print("  total_weeks:", res.total_weeks, "warnings:", res.warnings)

# ---- A: 中文顿号分隔的周次列
csv_a = "课程名称,星期,节次,周次,教师,地点\n高等数学,周一,1-2节,1、3、5周,张三,教学楼A202\n"
p = os.path.join(TMP, "a_dunhao.csv")
open(p, "w", encoding="utf-8").write(csv_a)
res = tabular.parse_file(p)
show("A: tabular 周次列 '1、3、5周'", res)
print("  raw weeks_text extracted:", repr(res.courses[0].weeks_text))

# ---- B: 非连续区间 "1-8、10-16周"
csv_b = "课程名称,星期,节次,周次,教师,地点\n大学英语,周二,3-4节,1-8、10-16周,李四,外语楼233\n"
p = os.path.join(TMP, "b_noncontig.csv")
open(p, "w", encoding="utf-8").write(csv_b)
res = tabular.parse_file(p)
show("B: tabular 周次列 '1-8、10-16周'", res)

# ---- C: 逗号分隔的非连续区间
csv_c = "课程名称,星期,节次,周次,教师,地点\n大学英语,周二,3-4节,1-8,10-16周,李四,外语楼233\n"
p = os.path.join(TMP, "c_comma.csv")
open(p, "w", encoding="utf-8").write(csv_c)
res = tabular.parse_file(p)
show("C: tabular 周次列 '1-8,10-16周'", res)

# ---- D: api.parse_file(total=20) 是否生效
res = api.parse_file(p, total=20)
show("D: api.parse_file(total=20) on '1-8,10-16周'", res)

# ---- E: 节次列写成 "1-2"（无“节”字）
csv_e = "课程名称,星期,节次,周次,教师,地点\n线性代数,周三,1-2,1-16周,王五,逸夫楼101\n"
p = os.path.join(TMP, "e_period.csv")
open(p, "w", encoding="utf-8").write(csv_e)
res = tabular.parse_file(p)
show("E: 节次列 '1-2'（无节字）", res)

# ---- F: weeks.py 自身对 '1-8、10-16周' 的处理
r = w.parse_week_expr("1-8、10-16周", total=20)
print("--- F: weeks.parse_week_expr('1-8、10-16周', total=20) ->", r.weeks, r.mode, repr(r.text), r.warnings)
r = w.parse_week_expr("1、3、5周", total=20)
print("--- F2: weeks.parse_week_expr('1、3、5周', total=20) ->", r.weeks, r.mode, repr(r.text), r.warnings)
