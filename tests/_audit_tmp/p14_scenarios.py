# -*- coding: utf-8 -*-
"""Probe 14: 两个 HIGH 级场景的端到端复现
   (1) 18 周学期导入后 total_weeks 被改成 16，且 17-18 周的课退化成「每周都上」
   (2) 导入 14 节作息 ⇒ 导入课程的时间显示错位（节次→时间映射整体错 12 格）"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

print("=== 场景 1：18 周学期被改回 16 周 ===")
data = core.blank_data()
print("   导入前 settings.total_weeks =", data.settings.total_weeks)
payload = {
    "courses": [
        {"name": "毕业设计", "day": 5, "start": 3, "end": 4,
         "weeks": {"mode": "custom", "text": "17-18"}},   # 只在第 17、18 周
    ],
    "periods": [],
    "total_weeks": 16,      # 导入器猜测/默认的学期总周数
}
added = schedule_import.apply_import(data, payload)
c = data.courses[0]
print("   导入后 settings.total_weeks =", data.settings.total_weeks)
print("   课程周次 =", c.weeks.to_dict())
print("   在 16 周里展开 =", sorted(core.expand_weeks(c.weeks, data.settings.total_weeks)))
print("   weeks_label =", core.weeks_label(c.weeks, data.settings.total_weeks))
print("   -> 期望只在第 17、18 周；实际变成每周都上，且学期被截成 16 周")

print()
print("=== 场景 2：导入 14 节作息 ⇒ 课程时间整体错位 ===")
data2 = core.blank_data()
n = len(data2.periods)
imported_periods = []
for i in range(14):
    imported_periods.append({"start": f"{8 + (i * 2) // 60:02d}:{((i * 2) % 60):02d}",
                             "end": f"{8 + (i * 2 + 40) // 60:02d}:{((i * 2 + 40) % 60):02d}"})
print("   用户原有作息:", n, "条；导入作息:", len(imported_periods), "条")
print("   导入作息的第 13 节 =", imported_periods[12], " 第 14 节 =", imported_periods[13])
schedule_import.apply_import(data2, {
    "courses": [{"name": "晚间课程", "day": 6, "start": 13, "end": 14,
                 "weeks": {"mode": "all", "text": ""}}],
    "periods": imported_periods,
    "total_weeks": 0})
c2 = data2.courses[0]
print("   导入后 periods 长度 =", len(data2.periods))
print("   课程声明第 13-14 节，界面时间 =", c2.time_text(data2.periods))
print("   periods[12] =", (data2.periods[12].start, data2.periods[12].end), " <- 实为导入作息第 1 条")
print("   期望显示导入作息第 13/14 节:", imported_periods[12], imported_periods[13])
