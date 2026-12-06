# -*- coding: utf-8 -*-
"""Probe 5: 编码(UTF-16/GBK)、空文件、缺列、单行、grid 缺「节次」列偏移、merge 丢 all。"""
import sys, os, io, csv, codecs
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, tabular, merge, models
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult

TMP = os.path.dirname(os.path.abspath(__file__))

def show(tag, res):
    print("---", tag)
    for c in res.courses:
        print(f"   name={c.name!r} day={c.day} {c.start}-{c.end} mode={c.mode!r} "
              f"weeks_text={c.weeks_text!r} parity={c.parity!r} weeks={c.week_list} issues={c.issues}")
    if res.warnings:
        print("   warnings:", res.warnings)

# ---------- 编码 ----------
csv_body = "课程名称,星期,节次,周次,教师,地点\n高等数学,周一,1-2节,1-16周,张三,A202\n"

p_u16 = os.path.join(TMP, "enc_utf16.csv")
open(p_u16, "wb").write(csv_body.encode("utf-16"))          # 带 BOM
p_u16nb = os.path.join(TMP, "enc_utf16_nobom.csv")
open(p_u16nb, "wb").write(csv_body.encode("utf-16-le"))      # 无 BOM
p_gbk = os.path.join(TMP, "enc_gbk.csv")
open(p_gbk, "wb").write(csv_body.encode("gbk"))
p_u8 = os.path.join(TMP, "enc_utf8.csv")
open(p_u8, "w", encoding="utf-8").write(csv_body)

for tag, path in [("UTF-8", p_u8), ("GBK", p_gbk), ("UTF-16(BOM)", p_u16), ("UTF-16(no BOM)", p_u16nb)]:
    try:
        rows = tabular._rows_from_csv(__import__("pathlib").Path(path))
        print(f"--- 编码 {tag}: header={rows[0] if rows else None}")
    except Exception as exc:
        print(f"--- 编码 {tag}: EXC {type(exc).__name__}: {exc}")

# ---------- 空文件 / 缺列 / 单行 ----------
p_empty = os.path.join(TMP, "empty.csv")
open(p_empty, "w").write("")
p_onlyheader = os.path.join(TMP, "onlyheader.csv")
open(p_onlyheader, "w", encoding="utf-8").write("课程名称,星期,节次,周次\n")
p_onerow = os.path.join(TMP, "onerow.csv")
open(p_onerow, "w", encoding="utf-8").write("课程名称,星期,节次,周次,教师,地点\n高等数学,周一,1-2节,1-16周,张三,A202\n")
p_nocols = os.path.join(TMP, "nocols.csv")
open(p_nocols, "w", encoding="utf-8").write("foo,bar,baz\n1,2,3\n")

for tag, path in [("空文件", p_empty), ("只有表头", p_onlyheader), ("单行数据", p_onerow), ("认不出列名", p_nocols)]:
    try:
        show(tag, tabular.parse_file(__import__("pathlib").Path(path)))
    except Exception as exc:
        print(f"--- {tag}: EXC {type(exc).__name__}: {exc}")

# ---------- grid 缺「节次」列 → 星期整体错位 ----------
grid_nofirst = "周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n3-4节,线代,大物,音乐,历史\n"
p_g2 = os.path.join(TMP, "grid_nofirst.csv")
open(p_g2, "w", encoding="utf-8").write(grid_nofirst)
show("grid 无节次列", tabular.parse_file(__import__("pathlib").Path(p_g2)))

grid_first = "节次,周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n3-4节,线代,大物,音乐,历史\n"
p_g1 = os.path.join(TMP, "grid_first.csv")
open(p_g1, "w", encoding="utf-8").write(grid_first)
show("grid 有节次列", tabular.parse_file(__import__("pathlib").Path(p_g1)))

# ---------- merge: 一条 all(无周次) + 一条 1-8 → 是否退化成 1-8 ----------
a = DraftCourse(name="高数", day=1, start=1, end=2, mode="all", weeks_text="", source="x")
b = DraftCourse(name="高数", day=1, start=1, end=2, mode="custom", weeks_text="1-8", source="x")
r1 = ImportResult(source="a", courses=[a]); r1.finalize()
r2 = ImportResult(source="b", courses=[b]); r2.finalize()
merged = merge.merge_results([r1, r2])
show("merge all + custom1-8", merged)
print("   merged total_weeks:", merged.total_weeks)

# ---------- merge: odd + even ----------
o = DraftCourse(name="体育", day=3, start=5, end=6, mode="odd", source="x")
e = DraftCourse(name="体育", day=3, start=5, end=6, mode="even", source="x")
ro = ImportResult(source="o", courses=[o]); ro.finalize()
re_ = ImportResult(source="e", courses=[e]); re_.finalize()
merged2 = merge.merge_results([ro, re_])
show("merge odd + even", merged2)

# ---------- merge: 同名同节次不同周次（1-8 / 9-16）----------
c1 = DraftCourse(name="英语", day=2, start=3, end=4, mode="custom", weeks_text="1-8", source="x")
c2 = DraftCourse(name="英语", day=2, start=3, end=4, mode="custom", weeks_text="9-16", source="x")
m1 = ImportResult(source="1", courses=[c1]); m1.finalize()
m2 = ImportResult(source="2", courses=[c2]); m2.finalize()
show("merge 1-8 + 9-16", merge.merge_results([m1, m2]))
