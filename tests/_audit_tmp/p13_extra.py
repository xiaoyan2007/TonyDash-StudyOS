# -*- coding: utf-8 -*-
"""Probe 13: 终局补充 —— .xls 回退、merge_adjacent 单双周损失、默认 total_weeks、parse_file 图片异常传播。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, cell_parser, tabular
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult
from campus_planner import core

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. 主程序默认学期周数 ===")
d = core.blank_data()
print("   default total_weeks =", d.settings.total_weeks, " 默认作息数 =", len(d.periods))

print()
print("=== B. .xls 文件被回退到文本解析 ⇒ 是否产生垃圾课程 ===")
p = TMP / "fake.xls"
p.write_bytes(bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"\x00\x01High Math Mon 1-2 1-16weeks" + bytes(200))
r = api.parse_file(p)
print("   warnings:", r.warnings)
print("   courses:", [(c.name, c.day, c.start, c.end) for c in r.courses][:6])
print("   课程数:", len(r.courses))

print()
print("=== C. merge_adjacent：单周半 + 双周半，finalize 之后 ===")
a = DraftCourse(name="体育", day=3, start=5, end=5, mode="custom", weeks_text="1-16", parity="odd", source="x")
b = DraftCourse(name="体育", day=3, start=6, end=6, mode="custom", weeks_text="1-16", parity="even", source="x")
res = ImportResult(source="ocr", courses=cell_parser.merge_adjacent([a, b]))
res.finalize()
for c in res.courses:
    print(f"   {c.name!r} {c.start}-{c.end} mode={c.mode} weeks_text={c.weeks_text!r} parity={c.parity!r} weeks={c.week_list}")
print("   期望：单周(1,3,..15) ∪ 双周(2,4,..16) = 1..16；实际见上")

print()
print("=== D. merge_adjacent：两半周次不同也被拼在一起 ===")
a = DraftCourse(name="体育", day=3, start=5, end=5, mode="custom", weeks_text="1-8", source="x")
b = DraftCourse(name="体育", day=3, start=6, end=6, mode="custom", weeks_text="9-16", source="x")
res = ImportResult(source="ocr", courses=cell_parser.merge_adjacent([a, b]))
res.finalize()
for c in res.courses:
    print(f"   {c.name!r} {c.start}-{c.end} mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list}")

print()
print("=== E. api.parse_file 对图片：OCR 引擎不可用时是否抛异常 ===")
try:
    res = api.parse_file(TMP / "not_exist.png")
    print("   不存在图片 -> warnings:", res.warnings)
except Exception as exc:
    print("   异常:", type(exc).__name__, exc)

print()
print("=== F. build_periods 丢掉 period 序号 ===")
r2 = api.parse_file(TMP / "u16bom.csv")
print("   tabular 结果 periods:", r2.periods)
from campus_planner.labkit.ttimport import cell_parser as cp
p3 = TMP / "periods.txt"
p3.write_text("周一\t08:00-08:45\n1-2节\t高数\n", encoding="utf-8")
r3 = api.parse_file(p3)
print("   文本结果 periods:", r3.periods)
print("   build_periods:", api.build_periods(r3))
