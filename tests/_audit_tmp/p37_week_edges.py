# -*- coding: utf-8 -*-
"""周次上限/粘连拆分边界用例。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import weeks as W

cases = ["1-35周", "29周", "1-16周", "1-8,10-16周", "1、3、5周", "16-18周", "18-20周",
         "1-30周", "31周", "20-25周", "2-19周", "5-45周", "13周"]
for c in cases:
    r = W.parse_week_expr(c, total=0, clamp_max=30)
    r2 = W.parse_week_expr(c, total=16)
    print(f"{c!r:14} total=0 -> mode={r.mode!r} weeks={r.weeks} warn={r.warnings}")
    print(f"{'':14} total=16 -> mode={r2.mode!r} weeks={r2.weeks} warn={r2.warnings}")
