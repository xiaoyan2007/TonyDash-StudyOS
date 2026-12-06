# -*- coding: utf-8 -*-
"""导入的课节次超出用户作息条数 ⇒ 内存里保留 start=13，重载落盘时被 clamp 到 12（课位移）。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

data = core.AppData()
data.periods = [core.Period(f"{8+i:02d}:00", f"{8+i:02d}:40") for i in range(12)]
data.settings.total_weeks = 18
payload = {"courses": [{"name": "高数", "day": 1, "start": 13, "end": 14,
                         "weeks": {"mode": "all", "text": ""}, "teacher": "", "location": ""}],
           "periods": [], "total_weeks": 0}
schedule_import.apply_import(data, payload)
c = data.courses[0]
print("内存中:", c.name, "start=", c.start, "end=", c.end, "time_text=", repr(c.time_text(data.periods)))
d = data.to_dict()
c2 = core._course_from_dict(d["courses"][0], len(core._periods_from_list(d["periods"])), d["settings"]["total_weeks"])
print("重载后:", c2.name, "start=", c2.start, "end=", c2.end, "  ← 节次被 clamp")
