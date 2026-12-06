import sys; sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date, datetime, timedelta
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

from campus_planner import core, widgets
from campus_planner.pages import exams, home

print("=== F1-ui: 主页清单勾掉后是否落盘 ===")
h = home.HomePage()
d = core.AppData()
h.set_data(d)
h._dismiss_checklist()
print("checklist_dismissed =", d.settings.checklist_dismissed)
print("changed 信号已发出（由 main._on_home_changed 落盘）")

print("=== F10/F11-ui: 考试状态翻转后是否重渲染 + 重算 _next ===")
now = datetime.now()
e1 = core.Exam("e1", "已经结束的高数", date=(now - timedelta(hours=3)).date().isoformat(), start_time="08:00", duration=60)
e2 = core.Exam("e2", "下一场英语", date=(now + timedelta(days=2)).date().isoformat(), start_time="09:00", duration=120)
data = core.AppData()
data.exams = [e1, e2]
pg = exams.ExamPage()
pg.set_data(data)
calls = {"render": 0, "hero": 0}
orig_render = pg._render_list
orig_hero = pg._update_hero
def r():
    calls["render"] += 1
    return orig_render()
def h_():
    calls["hero"] += 1
    return orig_hero()
pg._render_list = r
pg._update_hero = h_
print("set_data 后 _next =", pg._next.name if pg._next else None)
# 手动把 e1 状态翻成 done：_next 本应是 e2
pg._next = e1
pg._last_status = "live"
pg._tick()
print("_next 现在 =", pg._next.name if pg._next else None)
print("_render_list 调用次数 =", calls["render"], "（应为 >=1）")
print("_update_hero 调用次数 =", calls["hero"], "（应为 >=1）")
