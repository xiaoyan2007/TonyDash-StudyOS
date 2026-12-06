"""P21: 考试页倒计时「下一场考试」只在 set_data 时计算 _next，
考试结束后不会自动跳到下一场 —— hero 永远显示"考试已结束"。

  campus_planner/pages/exams.py:327-329  set_data: self._next = upcoming_exams(...)[0]
  campus_planner/pages/exams.py:406-439  _tick(): 只看 self._next，不重算 _next
  => 第一场考完后，_next 仍是已结束的那场，倒计时停在"考试已结束"，
     后面还有考试也不显示。

用法: python tests/_audit_tmp/p21_next_exam_stuck.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)
w.go(3)
pump(120)
page = w._page_objs[3]

now = datetime.now()
today = now.strftime("%Y-%m-%d")
tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")

finished = core.Exam(id="e1", name="already-finished", date=today,
                     start_time=(now - timedelta(hours=2)).strftime("%H:%M"), duration=60)
upcoming = core.Exam(id="e2", name="tomorrow-exam", date=tomorrow,
                     start_time=(now + timedelta(hours=2)).strftime("%H:%M"), duration=60)

w.data.exams = [finished, upcoming]
page.set_data(w.data)
pump(60)

print("upcoming_exams(data.exams) ->",
      [e.name for e in core.upcoming_exams(w.data.exams)])
print("page._next ->", page._next.name if page._next else None)
print("hero caption:", page.cd_caption.text().encode('unicode_escape').decode())
print("hero days   :", page.cd_days.text())
print()

# 让第一场"结束"（status 变 done）
page._tick()
pump(60)
print("--- 第一场已结束，_tick() 之后 ---")
print("page._next ->", page._next.name if page._next else None,
      "(还是已结束的那场)")
print("core.exam_status(_next) =", core.exam_status(page._next))
print("hero caption:", page.cd_caption.text().encode('unicode_escape').decode())
print("=> 明天还有一场考试，但倒计时区显示的是已结束的一场")
print("done")
