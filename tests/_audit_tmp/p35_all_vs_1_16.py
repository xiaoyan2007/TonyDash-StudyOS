# -*- coding: utf-8 -*-
"""F18: CSV 里写「1-16周」→ 解析成 mode='all'，payload 里 weeks 变成 {'mode':'all','text':''}
→ 用户事后把学期周数改成 20 → 该课被放大成 1-20 周（原本只上 1-16 周）。"""
import sys, os, pathlib, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api
from campus_planner import core, schedule_import

tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_"))
csv = tmp / "f18.csv"
csv.write_text("课程,星期,节次,周次,教师,地点\n高数,周一,1-2节,1-16周,王老师,教三-201\n", encoding="utf-8")
r = api.parse_file(csv)
for c in r.courses:
    print("解析结果: name=%r mode=%r weeks_text=%r weeks=%s total=%s"
          % (c.name, c.mode, c.weeks_text, c.week_list, r.total_weeks))
    print("to_core_kwargs ->", c.to_core_kwargs())

payload = {"courses": [c.to_core_kwargs() for c in r.courses],
           "periods": api.build_periods(r),
           "total_weeks": int(r.total_weeks or 0),
           "source": "csv"}
print("发给主程序的载荷 weeks =", payload["courses"][0]["weeks"], " total_weeks =", payload["total_weeks"])

data = core.AppData()
data.settings.total_weeks = 20
schedule_import.apply_import(data, payload)
print("导入后 settings.total_weeks =", data.settings.total_weeks)
c = data.courses[0]
print("课程 weeks =", c.weeks)
print("用户把学期改成 20 周后实际展开 =", core.expand_weeks(c.weeks, 20))
print("（源表写的是 1-16 周，第 17-20 周不该有课）")
