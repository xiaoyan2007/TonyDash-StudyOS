# -*- coding: utf-8 -*-
"""F4 (作息索引错位) / F11 (越界周次) / 粘贴长表 CSV 的额外确认。"""
import sys, os, pathlib, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, text_parser
from campus_planner import core, schedule_import

tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_"))

print("########## F4 导入的作息被追加到末尾 ⇒ 节次→时间 映射错位 ##########")
data = core.AppData()
# 用户自己的作息：第 1-12 节 08:05-08:45 ...
data.periods = [core.Period("08:05", "08:45")] + [core.Period(f"{9+i:02d}:00", f"{9+i:02d}:40") for i in range(11)]
data.settings.total_weeks = 20
print("   导入前 periods 长度 =", len(data.periods), " periods[4] =", data.periods[4])
# 导入的作息表完全不同（第 1 节 19:00-19:40 ...）
payload = {
    "courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "all", "text": ""}, "teacher": "", "location": ""}],
    "periods": [{"start": "19:00", "end": "19:40"}, {"start": "19:50", "end": "20:30"}],
    "total_weeks": 0,
}
schedule_import.apply_import(data, payload)
print("   导入后 periods 长度 =", len(data.periods))
for i, p in enumerate(data.periods):
    print(f"      periods[{i}] = {p.start}-{p.end}")
c = data.courses[0]
print("   课程 高数 声明 第 1-2 节 → time_text =", repr(c.time_text(data.periods)))
print("   （导入表说第 1 节是 19:00，但课程取 periods[0] =", data.periods[0].start, "）")

print()
print("########## F11a payload 带 total_weeks=16 时，越界周次静默变『每周都上』 ##########")
d = core.AppData(); d.settings.total_weeks = 16
schedule_import.apply_import(d, {"courses": [{"name": "体育", "day": 1, "start": 1, "end": 2,
    "weeks": {"mode": "custom", "text": "17-20"}}], "periods": [], "total_weeks": 16})
for c in d.courses:
    print(f"   {c.name} weeks={c.weeks} -> 上课周={core.expand_weeks(c.weeks, 16)}")

print()
print("########## F11b payload total_weeks=0 时，越界周次保留但展开为空（课程在课表里彻底不显示） ##########")
d = core.AppData(); d.settings.total_weeks = 16
schedule_import.apply_import(d, {"courses": [{"name": "体育", "day": 1, "start": 1, "end": 2,
    "weeks": {"mode": "custom", "text": "17-20"}}], "periods": [], "total_weeks": 0})
for c in d.courses:
    print(f"   {c.name} weeks={c.weeks} -> 上课周={core.expand_weeks(c.weeks, 16)}  (空 ⇒ 该课永不显示)")

print()
print("########## 粘贴长表 CSV：课程名把教师/地点也吞进去 ##########")
csv_text = "课程,星期,节次,周次,教师,地点\n高数,周一,1-2节,1-16周,王老师,教三-201\n"
r = text_parser.parse_text(csv_text)
for c in r.courses:
    print(f"   name={c.name!r} teacher={c.teacher!r} location={c.location!r} weeks_text={c.weeks_text!r}")
