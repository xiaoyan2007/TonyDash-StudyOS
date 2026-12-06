# -*- coding: utf-8 -*-
"""F4 定稿：导入的作息与用户现有作息时段不同 ⇒ 导入课程显示的是用户旧作息的时间。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

data = core.AppData()
data.periods = [core.Period(f"{8+i:02d}:00", f"{8+i:02d}:40") for i in range(12)]  # 用户：08:00-08:40 ...
data.settings.total_weeks = 20
payload = {
    "courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "all", "text": ""}, "teacher": "", "location": ""}],
    # 导入表给的作息：第 1 节 19:00-19:40，第 2 节 19:50-20:30 …
    "periods": [{"start": "19:00", "end": "19:40"}, {"start": "19:50", "end": "20:30"}],
    "total_weeks": 0,
}
schedule_import.apply_import(data, payload)
print("导入后 periods 长度 =", len(data.periods), "（用户 12 + 导入 2）")
for i, p in enumerate(data.periods):
    print(f"   periods[{i}] = {p.start}-{p.end}")
c = data.courses[0]
print("导入的课『高数』第 1-2 节 → 显示时间 =", repr(c.time_text(data.periods)))
print("期望（按导入表）= '19:00–20:30'，实际用的是用户原有作息 periods[0]/[1] =",
      data.periods[0].start, "/", data.periods[1].start)
