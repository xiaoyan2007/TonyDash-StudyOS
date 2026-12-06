# -*- coding: utf-8 -*-
"""Probe 16: 表格路径（CSV）周次列：顿号 vs 逗号 vs 引号，逐个确认最终 weeks_text/week_list"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import tabular, api

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))

variants = {
    "顿号": "1、3、5周",
    "逗号(引号)": '"1,3,5周"',
    "逗号(不加引号)": "1,3,5周",
    "顿号两段": '"10-12、14-16周"',
    "顿号区间": '"1-8、10-16周"',
}
for label, raw in variants.items():
    p = TMP / f"z_{label}.csv"
    p.write_text(f'课程名称,星期,节次,周次,教师,地点\n体育,周三,5-6节,{raw},李雷,操场\n',
                 encoding="utf-8")
    r = tabular.parse_file(p)
    c = r.courses[0]
    print(f"{label:14s} raw={raw:22s} -> mode={c.mode:7s} weeks_text={c.weeks_text!r:18s} weeks={c.week_list} issues={c.issues}")
