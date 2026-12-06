# -*- coding: utf-8 -*-
"""Probe 7: 关键确认 —— 周次分隔符丢失、单/双周合并丢信息、作息索引错位、学期总周数被改写。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, text_parser, merge, cell_parser
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult
from campus_planner import core, schedule_import

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

def csv_case(name, weeks_cell):
    p = TMP / f"wk_{name}.csv"
    p.write_text(f"课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,{weeks_cell},李雷,操场\n", encoding="utf-8")
    r = tabular.parse_file(p)
    c = r.courses[0]
    print(f"[{name}] 周次列={weeks_cell!r} -> mode={c.mode!r} weeks_text={c.weeks_text!r} "
          f"weeks={c.week_list} issues={c.issues} total={r.total_weeks}")

print("=== A. 周次列顿号/分隔符 ===")
csv_case("dunhao", "10、16周")
csv_case("dunhao3", "1、3、5周")
csv_case("dunhao_range", "1-8、10-16周")
csv_case("comma", "1,3,5周")
csv_case("ambiguous", "10、16周")

print()
print("=== B. 文本课表格：表头缺『节次』列 → 星期错位 ===")
text = "周一\t周二\t周三\t周四\t周五\n1-2节\t高数\t英语\t体育\t思政\n"
r = text_parser.parse_text(text, source="paste")
for c in r.courses:
    print(f"   {c.name!r} -> day={c.day} {c.start}-{c.end} issues={c.issues}")

print()
print("=== C. merge_adjacent：单周 + 双周 两半合并 ===")
a = DraftCourse(name="体育", day=3, start=5, end=5, mode="custom", weeks_text="1-16", parity="odd", source="x")
b = DraftCourse(name="体育", day=3, start=6, end=6, mode="custom", weeks_text="1-16", parity="even", source="x")
merged = cell_parser.merge_adjacent([a, b])
for c in merged:
    print(f"   {c.name!r} {c.start}-{c.end} mode={c.mode} weeks_text={c.weeks_text!r} parity={c.parity!r} note={c.note!r}")

print()
print("=== D. 作息索引错位：导入的『第13节』课程 ===")
data = core.blank_data()
data.settings.total_weeks = 20
print("   原有 periods:", len(data.periods))
payload = {
    "courses": [{"name": "晚自习", "day": 6, "start": 13, "end": 13,
                 "weeks": {"mode": "all", "text": ""}}],
    "periods": [{"start": f"19:{i:02d}", "end": f"19:{i+30:02d}"} for i in range(0, 24, 2)][:12],
    "total_weeks": 0,
}
schedule_import.apply_import(data, payload)
c = data.courses[0]
print(f"   课程 {c.name} 第{c.start}节 -> time_text={c.time_text(data.periods)!r}")
print(f"   periods[12] = {(data.periods[12].start, data.periods[12].end)}  <- 期望是导入的第13节时间")
print(f"   periods 总数 {len(data.periods)}（原 12 + 导入 12）")
print(f"   导入的第1节时间实际落在索引 {[i for i,p in enumerate(data.periods) if p.start=='19:00']}")

print()
print("=== E. 导入把用户的学期总周数从 20 改成 16 ===")
data = core.blank_data()
data.settings.total_weeks = 20
payload = {"courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                        "weeks": {"mode": "all", "text": ""}}],
           "periods": [], "total_weeks": 16}
schedule_import.apply_import(data, payload)
c = data.courses[0]
print("   settings.total_weeks:", data.settings.total_weeks)
print("   课程周次展开:", sorted(core.expand_weeks(c.weeks, data.settings.total_weeks)),
      " <- 真实学期 20 周，17-20 周的课消失了")

print()
print("=== F. merge 1-8 + 9-16 -> all，最终按用户学期展开 ===")
c1 = DraftCourse(name="英语", day=2, start=3, end=4, mode="custom", weeks_text="1-8", source="x")
c2 = DraftCourse(name="英语", day=2, start=3, end=4, mode="custom", weeks_text="9-16", source="x")
m1 = ImportResult(source="1", courses=[c1]); m1.finalize()
m2 = ImportResult(source="2", courses=[c2]); m2.finalize()
mg = merge.merge_results([m1, m2])
cc = mg.courses[0]
print("   merged mode:", cc.mode, "weeks_text:", repr(cc.weeks_text), "week_list:", cc.week_list)
print("   to_core_kwargs:", cc.to_core_kwargs()["weeks"])
print("   在 20 周学期里展开:", sorted(core.expand_weeks(core.WeekSpec(**cc.to_core_kwargs()["weeks"]), 20)))
