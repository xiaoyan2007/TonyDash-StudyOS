# -*- coding: utf-8 -*-
"""Probe 8: 补充确认 —— 粘贴路径 vs 表格路径的「、」差异、custom 周次越界、UTF-16 无 BOM 解码、
   merge odd+even 在 20 周学期的展开、OCR 引擎不可用时的报错。"""
import sys, os, pathlib, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, text_parser, merge, ocr
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult
from campus_planner import core

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. 同一段周次文本：粘贴路径 vs 表格路径 ===")
paste = "体育\t周三\t第5-6节\t1、3、5周\t李雷\t操场\n"
r = text_parser.parse_text(paste, source="paste")
for c in r.courses:
    print(f"   粘贴: {c.name!r} mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

p = TMP / "paste_vs_table.csv"
p.write_text("课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,1、3、5周,李雷,操场\n", encoding="utf-8")
r2 = tabular.parse_file(p)
for c in r2.courses:
    print(f"   表格: {c.name!r} mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

print()
print("=== B. 逗号引号正确的 CSV（Excel 导出）应正常 ===")
p2 = TMP / "quoted.csv"
p2.write_text('课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,"1,3,5周",李雷,操场\n', encoding="utf-8")
r3 = tabular.parse_file(p2)
for c in r3.courses:
    print(f"   引号CSV: {c.name!r} mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list}")

print()
print("=== C. custom 周次超出 total 时 core 侧的行为 ===")
for text, total in [("17-20", 16), ("13-16", 12), ("1-8,10-16", 16)]:
    got = core.parse_weeks_text(text, total)
    print(f"   core.parse_weeks_text({text!r}, total={total}) -> {got}")
    spec = core.WeekSpec("custom", text)
    if not got:
        print("      -> schedule_import.to_courses 会回退成 WeekSpec('all') ⇒ 变成每周都上")

print()
print("=== D. UTF-16 无 BOM 的 CSV：到底用哪个编码解出来的 ===")
raw = "课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("utf-16-le")
for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030", "utf-16"):
    try:
        t = raw.decode(enc)
        print(f"   {enc}: OK -> {t[:40]!r}")
    except UnicodeDecodeError as e:
        print(f"   {enc}: 失败 {e}")

print()
print("=== E. merge odd+even 在 20 周学期里的最终展开 ===")
o = DraftCourse(name="体育", day=3, start=5, end=6, mode="odd", source="x")
e = DraftCourse(name="体育", day=3, start=5, end=6, mode="even", source="x")
ro = ImportResult(source="o", courses=[o]); ro.finalize()
re_ = ImportResult(source="e", courses=[e]); re_.finalize()
mg = merge.merge_results([ro, re_])
c = mg.courses[0]
print("   merged:", c.mode, repr(c.weeks_text), c.week_list)
kw = c.to_core_kwargs()["weeks"]
print("   to_core_kwargs:", kw)
print("   20 周学期展开:", sorted(core.expand_weeks(core.WeekSpec(**kw), 20)))

print()
print("=== F. OCR 引擎不可用时的报错 ===")
try:
    print("   engine_available:", ocr.engine_available())
except Exception as exc:
    print("   engine_available 抛错:", type(exc).__name__, exc)
try:
    ocr.load_engine()
    print("   load_engine OK")
except Exception as exc:
    print(f"   load_engine -> {type(exc).__name__}: {exc}")
