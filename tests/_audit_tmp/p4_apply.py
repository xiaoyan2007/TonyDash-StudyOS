# -*- coding: utf-8 -*-
"""Probe 4: apply_import 行为 —— 作息去重/追加、total_weeks 覆盖、课程周次。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

def mk_data():
    d = core.blank_data()
    d.settings.total_weeks = 20   # 用户自己设的是 20 周学期
    return d

print("=== 场景1: 导入的作息被追加到末尾，索引错位 ===")
data = mk_data()
print("原有 periods:", [(p.start, p.end) for p in data.periods])
payload = {
    "courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "all", "text": ""}, "teacher": "张三", "location": "A202"}],
    "periods": [{"start": "08:00", "end": "08:45"}, {"start": "08:55", "end": "09:40"}],
    "total_weeks": 16,
}
added = schedule_import.apply_import(data, payload)
print("added:", added)
print("导入后 periods (前 4):", [(p.start, p.end) for p in data.periods[:4]], "len =", len(data.periods))
print("课程 time_text:", data.courses[0].time_text(data.periods))
print("settings.total_weeks:", data.settings.total_weeks, "  <- 用户原本 20")

print()
print("=== 场景2: 导入的作息与现有作息部分重叠 ===")
data = mk_data()
before = [(p.start, p.end) for p in data.periods]
payload2 = {
    "courses": [],
    "periods": [{"start": "08:00", "end": "08:45"}, {"start": "12:00", "end": "12:45"}],
    "total_weeks": 0,
}
schedule_import.apply_import(data, payload2)
after = [(p.start, p.end) for p in data.periods]
print("before len", len(before), "after len", len(after))
print("新增/重复项:", after[len(before):])
print("索引 0..2:", after[:3])

print()
print("=== 场景3: 同一门课已存在 -> 被静默跳过（周次不同也跳过）===")
data = mk_data()
data.courses.append(core.Course(id="x", name="高数", day=1, start=1, end=2,
                                weeks=core.WeekSpec("custom", "1-8")))
payload3 = {"courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                         "weeks": {"mode": "custom", "text": "9-16"}}], "periods": [], "total_weeks": 0}
added = schedule_import.apply_import(data, payload3)
print("added:", added, "(应为 0?)  现有课程周次:", data.courses[0].weeks)

print()
print("=== 场景4: custom 周次文本非法 ===")
data = mk_data()
payload4 = {"courses": [{"name": "体育", "day": 3, "start": 5, "end": 6,
                         "weeks": {"mode": "custom", "text": "abc"}}], "periods": [], "total_weeks": 20}
schedule_import.apply_import(data, payload4)
print("weeks:", data.courses[0].weeks)

print()
print("=== 场景5: 周次超出 total 被 core.parse_weeks_text 裁掉 ===")
data = mk_data()
payload5 = {"courses": [{"name": "马原", "day": 4, "start": 3, "end": 4,
                         "weeks": {"mode": "custom", "text": "1-8,10-16"}}], "periods": [], "total_weeks": 0}
schedule_import.apply_import(data, payload5)
c = data.courses[0]
print("weeks:", c.weeks, "-> expand:", sorted(core.expand_weeks(c.weeks, data.settings.total_weeks)))
