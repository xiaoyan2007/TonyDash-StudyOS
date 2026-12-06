import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, '.')
from campus_planner import core
from campus_planner.labkit.ttimport import weeks as w

cases = ['1-8, 10-16','1、3、5','第1-8周','1~8周','1-16周','单周','双周','1-16(单)',
         '第三至八周','十一至十六周','1-9(单)','3-4,6-10周','1-8,10-16周','第1周,3周,5周','每周','第 1-8 周']
for c in cases:
    core_r = core.parse_weeks_text(c, 18)
    lab = w.parse_week_expr(c, total=18)
    print(f"{c!r:22} core={core_r}  lab={lab.weeks} mode={lab.mode}")
