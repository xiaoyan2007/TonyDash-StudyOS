# -*- coding: utf-8 -*-
"""Probe 2: 微查 extract_weeks_text / 周次列提取路径。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import fields

for s in ["1、3、5周", "1-8、10-16周", "1-8,10-16周", "1,3,5周", "1、3、5", "1-16周(单)", "第1-8周"]:
    print(repr(s), "-> extract_weeks_text:", repr(fields.extract_weeks_text(s)),
          "| parity:", repr(fields.extract_parity(s)),
          "| after tabular re.sub:", repr(__import__("re").sub(r"[^\d,\-]", "", fields.extract_weeks_text(s) or s)))
