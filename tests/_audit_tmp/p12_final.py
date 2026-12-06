# -*- coding: utf-8 -*-
"""Probe 12: 终局确认 —— 顿号周次(表格路径)严重性、UTF-16 无 BOM CSV 静默失败、
   自定义周次越界 ⇒ 变成「每周都上」、课表格星期错位、apply_import 作息索引错位。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, api, text_parser
from campus_planner.labkit.ttimport.weeks import parse_week_expr
from campus_planner import core, schedule_import

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. 表格路径：顿号周次的三种典型写法 ===")
cases = ["1、3、5周", "10-12、14-16周", "1-8、10-16周"]
for raw in cases:
    p = TMP / "z_dun.csv"
    p.write_text(f'课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,"{raw}",李雷,操场\n', encoding="utf-8")
    r = tabular.parse_file(p)
    c = r.courses[0]
    print(f"   周次列={raw!r} -> mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list}")
    print(f"      issues={c.issues}")

print()
print("=== B. 同样内容走粘贴路径（对照组） ===")
for raw in cases:
    r = text_parser.parse_text(f"体育\t周三\t第5-6节\t{raw}\t李雷\t操场\n")
    c = r.courses[0]
    print(f"   {raw!r} -> mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list}")

print()
print("=== C. parse_week_expr 直接看粘连串 ===")
for s in ["135", "1016", "10-1214-16", "1-810-16", "2-46-8"]:
    r = parse_week_expr(s)
    print(f"   {s!r} -> mode={r.mode} weeks={r.weeks} warnings={r.warnings}")

print()
print("=== D. UTF-16LE 无 BOM 的 CSV：端到端 ===")
raw = "课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("utf-16-le")
p = TMP / "u16.csv"
p.write_bytes(raw)
r = api.parse_file(p)
print("   warnings:", r.warnings)
print("   courses:", len(r.courses))
# 对照：UTF-16 带 BOM
p2 = TMP / "u16bom.csv"
p2.write_bytes("课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("utf-16"))
r2 = api.parse_file(p2)
print("   带BOM -> warnings:", r2.warnings, "courses:", len(r2.courses))
# 对照：GBK
p3 = TMP / "gbk.csv"
p3.write_bytes("课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("gbk"))
r3 = api.parse_file(p3)
print("   GBK -> warnings:", r3.warnings, "courses:", len(r3.courses))

print()
print("=== E. 自定义周次超出学期总周数 ⇒ apply_import 变成「每周都上」 ===")
data = core.blank_data()
data.settings.total_weeks = 16
added = schedule_import.apply_import(data, {"courses": [
    {"name": "实训", "day": 5, "start": 7, "end": 8, "weeks": {"mode": "custom", "text": "17-20"}},
], "periods": [], "total_weeks": 16})
c = data.courses[0]
print(f"   added={added} 课程周次={c.weeks.to_dict()}")
print(f"   展开(16周学期)={sorted(core.expand_weeks(c.weeks, 16))}  <- 期望只在 17-20 周，但 17-20 超出学期")
print(f"   settings.total_weeks={data.settings.total_weeks}")

print()
print("=== F. 课表格（CSV）表头首格是星期名 ⇒ 星期整体右移 ===")
p4 = TMP / "grid_shift.csv"
p4.write_text("周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n", encoding="utf-8")
r4 = tabular.parse_file(p4)
for c in r4.courses:
    print(f"   {c.name!r} -> day={c.day} {c.start}-{c.end}")

print()
print("=== G. 导入作息与用户作息：节次→时间映射错位 ===")
data = core.blank_data()
n0 = len(data.periods)
print("   用户原有作息数:", n0, "首条:", (data.periods[0].start, data.periods[0].end))
schedule_import.apply_import(data, {
    "courses": [{"name": "晚间研讨", "day": 6, "start": 13, "end": 14,
                 "weeks": {"mode": "all", "text": ""}}],
    "periods": [{"start": "19:00", "end": "19:40"}, {"start": "19:50", "end": "20:30"}],
    "total_weeks": 0})
c = data.courses[0]
print(f"   periods 长度={len(data.periods)}（{n0}+2）")
print(f"   导入课声明第13-14节 -> time_text={c.time_text(data.periods)!r}")
print(f"   periods[12]={(data.periods[12].start, data.periods[12].end)}  <- 实际取到的是导入作息表的第 1 条")
print(f"   periods[13]={(data.periods[13].start, data.periods[13].end)}")
