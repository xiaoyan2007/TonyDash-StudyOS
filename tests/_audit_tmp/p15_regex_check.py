# -*- coding: utf-8 -*-
"""Probe 15: 表格路径英文逗号周次为何只剩 '1'？—— 复查 fields.extract_weeks_text 与 RE_WEEKS_SUFFIX"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import fields, tabular

for raw in ["1,3,5周", "1、3、5周", "10,16周", "1-8,10-16周", "第1-8周，第10-16周"]:
    print(f"raw={raw!r}")
    print("   extract_weeks_text ->", repr(fields.extract_weeks_text(raw)))
    print("   extract_parity      ->", repr(fields.extract_parity(raw)))
    print("   RE_WEEKS_SUFFIX find:", [(m.group(0), m.group(1)) for m in fields.RE_WEEKS_SUFFIX.finditer(raw)])
    print()
