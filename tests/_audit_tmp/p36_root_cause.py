# -*- coding: utf-8 -*-
"""根因验证：result.total_weeks 预先设好时，「1-16周」保持 custom；不设时退化为 all。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport.models import DraftCourse, ImportResult

def run(total):
    c = DraftCourse(name="高数", day=1, start=1, end=2, mode="custom", weeks_text="1-16")
    r = ImportResult(source="x", courses=[c], total_weeks=total)
    r.finalize()
    return r

for t in (0, 16, 20):
    r = run(t)
    c = r.courses[0]
    print(f"total_weeks={t:>2} -> result.total_weeks={r.total_weeks} mode={c.mode!r} "
          f"weeks_text={c.weeks_text!r} weeks={c.week_list}")
