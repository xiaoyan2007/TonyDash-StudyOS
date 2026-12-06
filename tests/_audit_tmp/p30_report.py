# -*- coding: utf-8 -*-
"""Final consolidated reproduction for the audit report.
Run: cd "D:/Deskface/软件开发" && PYTHONIOENCODING=utf-8 python tests/_audit_tmp/p30_report.py
"""
import sys, os, csv, io, pathlib, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from campus_planner.labkit.ttimport import api, tabular, text_parser, merge
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult
from campus_planner import core, schedule_import

tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_"))
print("tmp:", tmp)

def show(r, label):
    print(f"--- {label}: courses={len(r.courses)} warnings={r.warnings}")
    for c in r.courses:
        print(f"    name={c.name!r} day={c.day} start={c.start} end={c.end} mode={c.mode!r} "
              f"weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

print("\n########## F1 表格路径顿号周次被吞 (tabular.py:211) ##########")
csv1 = tmp / "f1.csv"
csv1.write_text("课程,星期,节次,周次,教师,地点\n高数,周一,1-2节,1、3、5周,王老师,教三-201\n", encoding="utf-8")
show(api.parse_file(csv1), "CSV 顿号周次")
csv1b = tmp / "f1b.csv"
csv1b.write_text("课程,星期,节次,周次,教师,地点\n高数,周一,1-2节,1,3,5周,王老师,教三-201\n", encoding="utf-8")
show(api.parse_file(csv1b), "CSV 未加引号的英文逗号(被当列分隔)")
txt = "课程,星期,节次,周次,教师,地点\n高数,周一,1-2节,1、3、5周,王老师,教三-201\n"
show(text_parser.parse_text(txt), "粘贴同一内容(正确)")

print("\n########## F2 api.parse_file 忽略 total (api.py:104/112/119) ##########")
r = api.parse_file(csv1, total=20)
print("   parse_file(total=20) -> result.total_weeks =", r.total_weeks)
r2 = api.parse_file(csv1)
print("   parse_file()          -> result.total_weeks =", r2.total_weeks)

print("\n########## F3+F4 apply_import 覆盖 total_weeks 并把作息追加到末尾 ##########")
data = core.AppData()
data.periods = [core.Period("08:05", "08:45")] + [core.Period(f"{9+i:02d}:00", f"{9+i:02d}:40") for i in range(11)]
data.settings.total_weeks = 20
print("   导入前 total_weeks =", data.settings.total_weeks, " 作息条数 =", len(data.periods))
payload = {
    "courses": [{"name": "体育", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "all", "text": ""}, "teacher": "", "location": ""},
                {"name": "高数", "day": 2, "start": 3, "end": 4,
                 "weeks": {"mode": "custom", "text": "1-16"}, "teacher": "", "location": ""}],
    "periods": [{"start": "19:00", "end": "19:40"}, {"start": "19:50", "end": "20:30"}],
    "total_weeks": 16, "source": "csv",
}
added = schedule_import.apply_import(data, payload)
print("   added =", added, " 导入后 total_weeks =", data.settings.total_weeks,
      " 作息条数 =", len(data.periods))
for c in data.courses:
    w = core.expand_weeks(c.weeks, data.settings.total_weeks)
    print(f"   {c.name}: weeks={c.weeks} -> 上课周={w}")
print("   periods[12] =", data.periods[12], "(用户原来只有 12 条作息)")

print("\n########## F5 apply_import 同名同节次不同周次被静默丢弃 (schedule_import.py:81-89) ##########")
data2 = core.AppData()
data2.courses.append(core.Course(id="c1", name="高数", teacher="旧老师", location="旧地点",
                                 day=1, start=1, end=2, weeks=core.WeekSpec("custom", "1-8")))
payload2 = {"courses": [{"name": "高数", "day": 1, "start": 1, "end": 2,
                         "weeks": {"mode": "custom", "text": "9-16"}, "teacher": "新老师", "location": "新地点"}],
            "periods": [], "total_weeks": 0}
added2 = schedule_import.apply_import(data2, payload2)
print("   added =", added2, "(应为 1)")
for c in data2.courses:
    print(f"   {c.name} weeks={c.weeks} teacher={c.teacher!r} location={c.location!r}")

print("\n########## F6 课表格缺『节次』列 → 星期整体右移 (tabular.py:174 / text_parser.py:92) ##########")
grid = tmp / "f6.csv"
grid.write_text("周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n3-4节,数学,历史,地理,政治\n", encoding="utf-8")
show(api.parse_file(grid), "课表格(无节次列)")
grid2 = tmp / "f6b.csv"
grid2.write_text("节次,周一,周二,周三,周四,周五\n1-2节,高数,英语,体育,思政\n3-4节,数学,历史,地理,政治\n", encoding="utf-8")
show(api.parse_file(grid2), "课表格(有节次列)")

print("\n########## F7 UTF-16 无 BOM 的 CSV 导入失败 (tabular.py:92-99) ##########")
u16 = tmp / "f7.csv"
u16.write_bytes("课程,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("utf-16-le"))
show(api.parse_file(u16), "UTF-16LE 无 BOM")
u16b = tmp / "f7b.csv"
u16b.write_bytes("课程,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("utf-16"))
show(api.parse_file(u16b), "UTF-16 带 BOM")
gbk = tmp / "f7c.csv"
gbk.write_bytes("课程,星期,节次,周次\n高数,周一,1-2节,1-16周\n".encode("gbk"))
show(api.parse_file(gbk), "GBK")

print("\n########## F8 merge 把单双周/分段合并成 all，『每周』被降级 (merge.py:70-77) ##########")
def res(c):
    r = ImportResult(source="s", courses=[c]); r.finalize(); return r
odd = DraftCourse(name="体育", day=1, start=1, end=2, mode="odd")
even = DraftCourse(name="体育", day=1, start=1, end=2, mode="even")
m = merge.merge_results([res(odd), res(even)])
for c in m.courses:
    print(f"   odd+even -> mode={c.mode!r} weeks_text={c.weeks_text!r} weeks={c.week_list}")
allc = DraftCourse(name="体育", day=1, start=1, end=2, mode="all")
cust = DraftCourse(name="体育", day=1, start=1, end=2, mode="custom", weeks_text="1-8")
m2 = merge.merge_results([res(allc), res(cust)])
for c in m2.courses:
    print(f"   all+custom(1-8) -> mode={c.mode!r} weeks_text={c.weeks_text!r} weeks={c.week_list} issues={c.issues}")

print("\n########## F9 merge_adjacent 丢双周半 (cell_parser.py:247-275) ##########")
from campus_planner.labkit.ttimport import cell_parser
h1 = DraftCourse(name="体育", day=1, start=1, end=2, mode="custom", weeks_text="1-16", parity="odd")
h2 = DraftCourse(name="体育", day=1, start=3, end=4, mode="custom", weeks_text="1-16", parity="even")
merged = cell_parser.merge_adjacent([h1, h2])
r3 = ImportResult(source="s", courses=merged); r3.finalize()
for c in r3.courses:
    print(f"   单周半+双周半 -> mode={c.mode!r} parity={c.parity!r} weeks_text={c.weeks_text!r} weeks={c.week_list}")

print("\n########## F11 自定义周次越界 → 静默变成『每周都上』 (schedule_import.py:56-58 / core.py:155-175) ##########")
print("   core.parse_weeks_text('17-20', 16) ->", core.parse_weeks_text("17-20", 16))
d3 = core.AppData(); d3.settings.total_weeks = 16
schedule_import.apply_import(d3, {"courses": [{"name": "体育", "day": 1, "start": 1, "end": 2,
    "weeks": {"mode": "custom", "text": "17-20"}}], "periods": [], "total_weeks": 0})
for c in d3.courses:
    print(f"   {c.name} weeks={c.weeks} -> 上课周={core.expand_weeks(c.weeks, 16)}")

print("\n########## F16 节次列缺『节』字 ##########")
np = tmp / "f16.csv"
np.write_text("课程,星期,节次,周次\n高数,周一,1-2,1-16周\n", encoding="utf-8")
show(api.parse_file(np), "长表 节次=1-2(无节字)")

print("\n########## F13 core._periods_from_list 只取前 16 条 (core.py:512) ##########")
raw = [{"start": f"{8+i:02d}:00", "end": f"{8+i:02d}:40"} for i in range(20)]
print("   传入 20 条作息 -> 落盘后条数 =", len(core._periods_from_list(raw)))
