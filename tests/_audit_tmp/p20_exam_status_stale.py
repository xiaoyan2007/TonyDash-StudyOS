"""P20: 考试卡片状态 chip 在状态翻转后不重绘（refresh_requested 只接到 _sync_chrome）。

证据：
  campus_planner/pages/exams.py:406-439  _tick() 状态翻转 -> self.refresh_requested.emit() 后 return
  campus_planner/pages/exams.py:122-124  卡片状态 chip 在构造时写死（STATUS_TEXT[status]）
  campus_planner/main.py:308             page.refresh_requested.connect(self._sync_chrome)  <- 只刷侧栏
  => 卡片上的状态文字/进度条颜色不会更新，直到用户切页触发 set_data。

用法: python tests/_audit_tmp/p20_exam_status_stale.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtWidgets import QLabel  # noqa: E402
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
# 10 分钟前开始、60 分钟时长 => 现在状态是 live
ex = core.Exam(id="probe-live", name="probe-live-exam",
               date=now.strftime("%Y-%m-%d"),
               start_time=(now + timedelta(minutes=10)).strftime("%H:%M"),
               duration=60)
w.data.exams = [ex]
page.set_data(w.data)
pump(60)

from campus_planner.pages.exams import STATUS_TEXT  # noqa: E402

truth = core.exam_status(ex)
print("core.exam_status(exam) =", truth, "->", STATUS_TEXT.get(truth).encode('unicode_escape').decode())
print("page._next is exam?", page._next is ex, "| page._last_status =", page._last_status)


from campus_planner import widgets  # noqa: E402


def card_chip_texts():
    out = []
    for chip in page.findChildren(widgets.Chip):
        t = chip.text()
        if t in STATUS_TEXT.values():
            out.append(t)
    return out


print("chip on card BEFORE _tick:", [t.encode('unicode_escape').decode() for t in card_chip_texts()])

# 时间推进：把考试改成已经开始（模拟 wait -> live 翻转）
ex.start_time = (now - timedelta(minutes=1)).strftime("%H:%M")
print("after time moves: core.exam_status(exam) =", core.exam_status(ex))
renders = {"n": 0}
orig = page._render_list


def counted():
    renders["n"] += 1
    return orig()


page._render_list = counted
page._tick()
pump(60)
print("_render_list() calls during _tick():", renders["n"])
print("chip on card AFTER  _tick:", [t.encode('unicode_escape').decode() for t in card_chip_texts()])
expect = STATUS_TEXT.get(core.exam_status(ex))
print("expected chip now:", expect.encode('unicode_escape').decode())
print("actual chip now  :", [t.encode('unicode_escape').decode() for t in card_chip_texts()])
print("=> STALE:", expect not in card_chip_texts())
print()
print("only MainWindow._sync_chrome was called (main.py:308) -> sidebar refreshed, page not")
print("done")
