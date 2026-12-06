# -*- coding: utf-8 -*-
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import fields

print("PATTERN:", fields.RE_WEEKS_SUFFIX.pattern)
for s in ["1-8,10-16周", "1、3、5周", "1-8、10-16周", "1-16周"]:
    print(repr(s), "finditer:", [m.group(0) for m in fields.RE_WEEKS_SUFFIX.finditer(s)],
          "groups:", [m.group(1) for m in fields.RE_WEEKS_SUFFIX.finditer(s)])
