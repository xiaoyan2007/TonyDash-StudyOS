"""P8: 导入课表后 total_weeks 变化与主窗口周次的一致性；主题重建后课程表搜索词是否丢失。

用法: python tests/_audit_tmp/p8_import_week.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402
from campus_planner import schedule_import  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)

print("=== A) 导入改变 total_weeks 后，主窗口 week / 侧栏 / 课程表周次 ===")
w.go(1)
pump(80)
print("before: settings.total_weeks =", w.data.settings.total_weeks)
print("before: main.week =", w.week, "| sidebar =", w.week_line.text())
print("before: schedule page week =", w.schedule_page.week)

payload = {
    "total_weeks": 20,
    "courses": [
        {"name": "导入的课程", "day": 3, "start": 1, "end": 2, "teacher": "", "location": ""},
    ],
    "periods": [{"start": "08:00", "end": "09:40"}],
}
added = schedule_import.apply_import(w.data, payload)
print("added =", added, "| settings.total_weeks now =", w.data.settings.total_weeks)
w._on_import_applied(payload)
pump(150)
print("after : main.week =", w.week, "| sidebar =", w.week_line.text())
print("after : schedule page week =", w.schedule_page.week)
print("after : current page index =", w.stack.currentIndex())
print("after : schedule eyebrow =", w.schedule_page.header.title.text(), "|",
      w.schedule_page.header.eyebrow.text())
print("MISMATCH? sidebar week != schedule week:",
      int(w.week_line.text().split()[1]) != w.schedule_page.week)

print()
print("=== B) 主题切换后课程表页重建：搜索词是否保留 ===")
w2 = MainWindow()
w2.show()
pump(120)
w2.go(1)
pump(80)
w2.schedule_page.search_box.setText("高数")
w2.schedule_page._on_search("高数")
pump(50)
print("before toggle: search attr =", repr(w2.schedule_page.search),
      "| search_box =", repr(w2.schedule_page.search_box.text()))
w2.toggle_theme()
pump(400)
w2.go(1)
pump(120)
print("after  toggle: search attr =", repr(w2.schedule_page.search),
      "| search_box =", repr(w2.schedule_page.search_box.text()))

print()
print("=== C) Toast 重复连接计数（hide_animated 每次都 connect） ===")
from PySide6.QtWidgets import QApplication  # noqa: E402
from campus_planner import widgets  # noqa: E402

host = widgets.ToastHost(w2)
t = widgets.Toast(host)
for i in range(4):
    t.hide_animated()
pump(50)
print("receivers on _fade.finished signal:", t._fade.receivers(t._fade.finished))
