# -*- coding: utf-8 -*-
"""Probe 29: merge.py —— 「每周都上」与「1-8周」合并 ⇒ 「每周」被降级成只上 1-8 周（周次丢失）"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport.merge import merge_results
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult

print("=== A. all + custom(1-8) ===")
a = DraftCourse(name="体育", day=1, start=1, end=2, mode="all", source="a")
b = DraftCourse(name="体育", day=1, start=1, end=2, mode="custom", weeks_text="1-8", source="b")
r1 = ImportResult(source="a", courses=[a]); r1.finalize()
r2 = ImportResult(source="b", courses=[b]); r2.finalize()
print("   源1:", [(c.name, c.mode, c.weeks_text, c.week_list) for c in r1.courses])
print("   源2:", [(c.name, c.mode, c.weeks_text, c.week_list) for c in r2.courses])
m = merge_results([r1, r2])
for c in m.courses:
    print(f"   合并后: {c.name!r} mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

print()
print("=== B. 单周(odd) + 双周(even) ===")
o = DraftCourse(name="体育", day=1, start=1, end=2, mode="odd", weeks_text="", source="a")
e = DraftCourse(name="体育", day=1, start=1, end=2, mode="even", weeks_text="", source="b")
r1 = ImportResult(source="a", courses=[o]); r1.finalize()
r2 = ImportResult(source="b", courses=[e]); r2.finalize()
print("   源1:", [(c.mode, c.week_list) for c in r1.courses])
print("   源2:", [(c.mode, c.week_list) for c in r2.courses])
m2 = merge_results([r1, r2])
for c in m2.courses:
    print(f"   合并后: mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list} total={m2.total_weeks}")

print()
print("=== C. 教师/地点：短名 vs 长名 ===")
t1 = DraftCourse(name="体育", day=1, start=1, end=2, mode="all", teacher="王", location="操场", source="a")
t2 = DraftCourse(name="体育", day=1, start=1, end=2, mode="all", teacher="王老师", location="东操场", source="b")
r1 = ImportResult(source="a", courses=[t1]); r1.finalize()
r2 = ImportResult(source="b", courses=[t2]); r2.finalize()
m3 = merge_results([r1, r2])
for c in m3.courses:
    print(f"   合并后 teacher={c.teacher!r} location={c.location!r}")
