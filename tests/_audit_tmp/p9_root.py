# -*- coding: utf-8 -*-
"""Probe 9: 精确定位 tabular 表格路径周次丢失的根因 + 其它边角。"""
import sys, os, pathlib, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, fields
from campus_planner.labkit.ttimport.weeks import parse_week_expr

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

print("=== A. fields.extract_weeks_text / re.sub / parse_week_expr 三段对照 ===")
for raw in ["10、16周", "1、3、5周", "1-8、10-16周", "1-8,10-16周", "单周", "双周", "1-16周(单)",
            "第1-16周", "1、3、5、7、9、11、13、15周", "3-4、9-10周"]:
    ex = fields.extract_weeks_text(raw)
    sub = re.sub(r"[^\d,\-]", "", ex or raw)
    r = parse_week_expr(sub or "")
    print(f"  raw={raw!r}\n     extract={ex!r}  re.sub={sub!r}  -> mode={r.mode} weeks={r.weeks} warn={r.warnings}")

print()
print("=== B. 表格路径：逐列打印 mapping，确认『周次』列有没有被识别 ===")
p = TMP / "b_map.csv"
p.write_text("课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,10、16周,李雷,操场\n", encoding="utf-8")
rows = tabular.rows_from_file(p)
print("   rows:", rows)
print("   map_columns:", tabular.map_columns(rows[0]))
print("   _is_grid_shape:", tabular._is_grid_shape(rows))
r = tabular.parse_file(p)
for c in r.courses:
    print(f"   course: {c.name!r} teacher={c.teacher!r} loc={c.location!r} day={c.day} "
          f"{c.start}-{c.end} mode={c.mode} weeks_text={c.weeks_text!r} parity={c.parity!r} issues={c.issues}")

print()
print("=== C. 同一份数据但周次写成 '10,16周'（英文逗号，CSV 需引号） ===")
p2 = TMP / "b_map2.csv"
p2.write_text('课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,"10,16周",李雷,操场\n', encoding="utf-8")
r2 = tabular.parse_file(p2)
for c in r2.courses:
    print(f"   course: mode={c.mode} weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

print()
print("=== D. 单双周：表格路径 vs 粘贴路径 ===")
for raw in ["单周", "双周", "1-16周(单)"]:
    p3 = TMP / "b_par.csv"
    p3.write_text(f'课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,"{raw}",李雷,操场\n', encoding="utf-8")
    rr = tabular.parse_file(p3)
    c = rr.courses[0]
    print(f"   表格 {raw!r}: mode={c.mode} parity={c.parity!r} weeks_text={c.weeks_text!r} weeks={c.week_list}")
    from campus_planner.labkit.ttimport import text_parser
    tr = text_parser.parse_text(f"体育\t周三\t第5-6节\t{raw}\t李雷\t操场\n")
    tc = tr.courses[0]
    print(f"   粘贴 {raw!r}: mode={tc.mode} parity={tc.parity!r} weeks_text={tc.weeks_text!r} weeks={tc.week_list}")

print()
print("=== E. 表格路径『周次』列缺失时的行为 ===")
p4 = TMP / "b_nocol.csv"
p4.write_text("课程名称,星期,节次,教师,地点\n体育,周三,5-6节,李雷,操场\n", encoding="utf-8")
r4 = tabular.parse_file(p4)
for c in r4.courses:
    print(f"   无周次列: mode={c.mode} weeks_text={c.weeks_text!r} issues={c.issues} map={tabular.map_columns(tabular.rows_from_file(p4))}")
