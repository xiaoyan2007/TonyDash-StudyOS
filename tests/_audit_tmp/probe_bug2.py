import sys, datetime
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, '.')
from campus_planner import core

raw = {
    "courses": [], "periods": [], "tasks": [], "exams": [],
    "settings": {"term_name":"2026秋", "term_start":"2026-09-15", "total_weeks":18,
                 "show_weekend": True, "theme_mode":"light", "glass":70, "hints":True},
}
d = core.AppData.from_dict(raw)
ts = d.settings.term_start
print("term_start from file:", ts, "weekday(0=Mon):", ts.weekday())
print("date_of_week_day(ts,1,1):", core.date_of_week_day(ts,1,1), "(应为 2026-09-14 周一)")
print("current_week on 2026-09-14 (应为1):", core.current_week(ts, 18, datetime.date(2026,9,14)))
print("current_week on 2026-09-21 (应为2):", core.current_week(ts, 18, datetime.date(2026,9,21)))
ex = core.Exam(id="e1", name="GaoShu", date="2026-09-21", start_time="08:05", duration=90)
c = core.Course(id="c1", name="GaoShu", day=1, start=1, end=2, weeks=core.WeekSpec("all",""))
d.courses=[c]; d.periods=core.default_periods(); d.exams=[ex]
print("exam_class_conflicts(9/21):", [x.name for x in core.exam_class_conflicts(ex, d)])
ics = core.build_ics(d)
print("ics DTSTART lines:", [l for l in ics.splitlines() if l.startswith("DTSTART")][:3])
