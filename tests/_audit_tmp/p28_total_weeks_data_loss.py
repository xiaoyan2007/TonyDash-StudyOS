# -*- coding: utf-8 -*-
"""Probe 28: HIGH —— 导入一次就把用户的 20 周学期改成 16 周，
   连带把用户已有的「每周都上」课程从 20 周砍到 16 周（第 17-20 周的课消失）。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

data = core.blank_data()
data.settings.total_weeks = 20
# 用户已有一门「每周都上」的课
data.courses.append(core.Course(id="c1", name="体育", day=3, start=1, end=2,
                                weeks=core.WeekSpec("all", "")))
print("导入前: settings.total_weeks =", data.settings.total_weeks)
print("        体育 上课周 =", sorted(core.expand_weeks(data.courses[0].weeks, data.settings.total_weeks)))

# 用户导入一张只写「1-16周」的表（表里最大周次是 16）
schedule_import.apply_import(data, {
    "courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "custom", "text": "1-16"}}],
    "periods": [], "total_weeks": 16})

print("导入后: settings.total_weeks =", data.settings.total_weeks)
print("        体育 上课周 =", sorted(core.expand_weeks(data.courses[0].weeks, data.settings.total_weeks)))
print("        高数 =", data.courses[1].weeks.to_dict(),
      "-> 展开", sorted(core.expand_weeks(data.courses[1].weeks, data.settings.total_weeks)))
print("        第 17-20 周还有课吗？", [c.name for c in data.courses
      if 17 in core.expand_weeks(c.weeks, data.settings.total_weeks)])
print("-> 用户原有 20 周学期被截成 16 周，第 17-20 周的课整体消失")
