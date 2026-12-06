"""P21b: 运行时「下一场考试」不会重新计算 —— 第一场考完后倒计时卡死在那一场。

场景：页面加载时 e1 还没开始（upcoming），随后时间流逝 e1 结束、e2 还在未来。
  campus_planner/pages/exams.py:327-329  set_data 只在加载时算 self._next
  campus_planner/pages/exams.py:406-419  _tick() 发现状态翻转 -> refresh_requested.emit() 然后 return
                                          （只重算 _last_status，不重算 _next、不刷新 hero）
  => hero 永远显示"考试已结束"，即使后面还有待考考试。

用法: python tests/_audit_tmp/p21b_next_exam_stuck.py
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

e1 = core.Exam(id="e1", name="first", date=today,
               start_time=(now + timedelta(minutes=30)).strftime("%H:%M"), duration=60)
e2 = core.Exam(id="e2", name="second", date=tomorrow,
               start_time=(now + timedelta(hours=2)).strftime("%H:%M"), duration=60)
w.data.exams = [e1, e2]
page.set_data(w.data)
pump(60)
print("page._next =", page._next.name, "| status =", core.exam_status(page._next))
print("hero caption:", page.cd_caption.text().encode('unicode_escape').decode())

# 时间流逝：e1 已经完全结束（start 3 小时前，60 分钟时长）
e1.start_time = (now - timedelta(hours=3)).strftime("%H:%M")
print("\n--- 时间流逝，e1 已考完 ---")
print("core.exam_status(e1) =", core.exam_status(e1))
print("page._last_status (缓存) =", page._last_status)
page._tick()
pump(80)
print("page._next =", page._next.name, "| status =", core.exam_status(page._next))
print("core.upcoming_exams ->", [e.name for e in core.upcoming_exams(w.data.exams)])
print("hero caption:", page.cd_caption.text().encode('unicode_escape').decode())
print("hero days   :", page.cd_days.text())
print("hero clock  :", page.cd_clock.text().encode('unicode_escape').decode())
print()
print("--- 再 tick 一次（状态已从 wait 变成 done 缓存）---")
page._tick()
pump(60)
print("hero caption:", page.cd_caption.text().encode('unicode_escape').decode())
print("hero days   :", page.cd_days.text())
print("hero clock  :", repr(page.cd_clock.text()))
print("page._next  =", page._next.name)
print()
print("=> 第一次状态翻转那一拍，_tick() 直接 return，hero 保持上一拍的旧文案")
print("=> 且 _next 不重算：明明还有 second 待考，倒计时仍指向已结束的 first")
print("done")
