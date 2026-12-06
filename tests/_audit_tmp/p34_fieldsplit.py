# -*- coding: utf-8 -*-
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import pdf_parser as P
head = '/教师:王老师/场地:教学楼A201/1-16周\n大学英语'
print("pattern:", P._FIELD_SPLIT.pattern)
print("parts:", P._FIELD_SPLIT.split(head))
print("HARD:", P._HARD_FIELD.split(P._FIELD_SPLIT.split(head)[-1]))
