# -*- coding: utf-8 -*-
"""Probe 6: 崩溃面 —— api.parse_file 各种畸形输入。"""
import sys, os, pathlib, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, text_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

cases = {
    "empty.txt": "",
    "garbage.txt": "!!!@@@###$$$%%%^^^&&&***((()))",
    "one_col.csv": "课程名称\n高等数学\n",
    "ragged.csv": "课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周,多余\n",
    "numeric.csv": "1,2,3,4\n5,6,7,8\n",
    "semi.csv": "课程名称;星期;节次;周次\n高数;周一;1-2节;1-16周\n",
    "enc_utf16_nobom.csv": None,  # 下面单独写
    "week_over30.csv": "课程名称,星期,节次,周次\n高数,周一,1-2节,1-35周\n",
    "bad_period.csv": "课程名称,星期,节次,周次\n高数,周一,第99节,1-16周\n",
    "weekday_bad.csv": "课程名称,星期,节次,周次\n高数,星期八,1-2节,1-16周\n",
    "name_empty.csv": "课程名称,星期,节次,周次\n,周一,1-2节,1-16周\n",
}
body = "课程名称,星期,节次,周次,教师,地点\n高等数学,周一,1-2节,1-16周,张三,A202\n"
for name, content in cases.items():
    p = TMP / name
    if name == "enc_utf16_nobom.csv":
        p.write_bytes(body.encode("utf-16-le"))
    else:
        p.write_text(content, encoding="utf-8")
    try:
        res = api.parse_file(p)
        print(f"[OK ] {name}: courses={len(res.courses)} warnings={res.warnings[:2]} "
              f"total={res.total_weeks}")
        for c in res.courses[:2]:
            print(f"       -> {c.name!r} d{c.day} {c.start}-{c.end} {c.mode} {c.weeks_text!r} {c.issues}")
    except Exception as exc:
        print(f"[EXC] {name}: {type(exc).__name__}: {exc}")

# 文本解析直接调用
for name, text in [("empty", ""), ("only_noise", "无\n无\n"), ("huge", "x\n" * 5000)]:
    try:
        r = text_parser.parse_text(text, source="paste")
        print(f"[OK ] text {name}: courses={len(r.courses)}")
    except Exception as exc:
        print(f"[EXC] text {name}: {type(exc).__name__}: {exc}")
