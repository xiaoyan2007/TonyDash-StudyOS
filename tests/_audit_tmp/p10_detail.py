# -*- coding: utf-8 -*-
"""Probe 10: 表格路径细节 + apply_import 数据丢失。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, text_parser, fields
from campus_planner import core, schedule_import

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. 节次列写 '1-2'（缺『节』字）与 '1-2节' 对比 ===")
for cell in ["1-2节", "1-2", "1-2小节", "第1-2节"]:
    p = TMP / "c_period.csv"
    p.write_text(f"课程名称,星期,节次,周次,教师,地点\n体育,周三,{cell},1-16周,李雷,操场\n", encoding="utf-8")
    r = tabular.parse_file(p)
    c = r.courses[0]
    print(f"   节次列={cell!r} -> start={c.start} end={c.end}  (extract_periods={fields.extract_periods(cell)})")

print()
print("=== B. 课表格：表头无『节次』列 → 星期整体右移（粘贴路径） ===")
t1 = "周一\t周二\t周三\t周四\t周五\n1-2节\t高数\t英语\t体育\t思政\n"
t2 = "节次\t周一\t周二\t周三\t周四\t周五\n1-2节\t高数\t英语\t体育\t思政\n"
for name, txt in [("表头无节次列", t1), ("表头有节次列", t2)]:
    r = text_parser.parse_text(txt)
    print(f"   {name}: " + ", ".join(f"{c.name!r}->day{c.day}" for c in r.courses))

print()
print("=== C. 同一张课表格（CSV）表头无『节次』列 ===")
p = TMP / "c_grid.csv"
p.write_text("周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n", encoding="utf-8")
r = tabular.parse_file(p)
print("   grid判定:", tabular._is_grid_shape(tabular.rows_from_file(p)))
for c in r.courses:
    print(f"   {c.name!r} -> day={c.day} {c.start}-{c.end} issues={c.issues}")

print()
print("=== D. apply_import 静默丢弃『同名同节次但周次不同』的第二段课 ===")
data = core.blank_data()
data.settings.total_weeks = 16
payload = {"courses": [
    {"name": "体育", "day": 3, "start": 5, "end": 6, "weeks": {"mode": "custom", "text": "1-8"}},
    {"name": "体育", "day": 3, "start": 5, "end": 6, "weeks": {"mode": "custom", "text": "9-16"}},
], "periods": [], "total_weeks": 0}
added = schedule_import.apply_import(data, payload)
c = data.courses[0]
print(f"   added={added}（导入 2 条）  最终课程数={len(data.courses)}")
print(f"   保留的周次={c.weeks.to_dict()}  <- 后半学期 9-16 周被静默丢弃")

print()
print("=== E. apply_import 遇到已存在课程时不更新教师/地点 ===")
data = core.blank_data()
schedule_import.apply_import(data, {"courses": [
    {"name": "体育", "day": 3, "start": 5, "end": 6, "weeks": {"mode": "all", "text": ""},
     "teacher": "旧老师", "location": "旧地点"}], "periods": [], "total_weeks": 0})
added = schedule_import.apply_import(data, {"courses": [
    {"name": "体育", "day": 3, "start": 5, "end": 6, "weeks": {"mode": "all", "text": ""},
     "teacher": "新老师", "location": "新地点"}], "periods": [], "total_weeks": 0})
c = data.courses[0]
print(f"   added={added}  teacher={c.teacher!r} location={c.location!r}  <- 新信息没进来")

print()
print("=== F. 导入课程节次超出用户现有作息数 → 时间显示为空 ===")
data = core.blank_data()
schedule_import.apply_import(data, {"courses": [
    {"name": "晚间研讨", "day": 6, "start": 15, "end": 16, "weeks": {"mode": "all", "text": ""}}],
    "periods": [], "total_weeks": 0})
c = data.courses[0]
print(f"   time_text={c.time_text(data.periods)!r}（用户只有 {len(data.periods)} 节作息）")
print()
print("=== G. 用户作息与导入作息重叠时的实际映射 ===")
data = core.blank_data()
print("   用户作息:", [(p.start, p.end) for p in data.periods][:3], "...")
schedule_import.apply_import(data, {
    "courses": [{"name": "导入课", "day": 1, "start": 1, "end": 1,
                 "weeks": {"mode": "all", "text": ""}}],
    "periods": [{"start": "07:00", "end": "07:40"}], "total_weeks": 0})
c = data.courses[0]
print(f"   导入课声明第1节 -> time_text={c.time_text(data.periods)!r}")
print(f"   periods 长度={len(data.periods)}（导入的 07:00-07:40 落在索引 {len(data.periods)-1}）")
