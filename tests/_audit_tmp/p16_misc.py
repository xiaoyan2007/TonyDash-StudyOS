"""P16: 三个小问题一起验：
 (a) _save_now 抛非 OSError 后，状态栏是否永远停在「正在保存…」；
 (b) todo 页 QTimer.singleShot(320, self.refresh) 在主题重建（页面被删）后触发 → RuntimeError；
 (c) exams/home 页的 1s 定时器在页面不可见时是否仍在跑（隐藏页仍在做无用功）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)

print("=== (a) 保存失败后状态栏 ===")
w = MainWindow()
w.show()
pump(150)
print("status before:", repr(w.status_label.text()))

orig = core.save_data


def boom(data, path=None):
    raise ValueError("序列化失败")


core.save_data = boom
w._save_timer.start()          # 模拟 commit()
pump(600)                      # 让去抖保存触发
core.save_data = orig
print("status after failed save:", repr(w.status_label.text()))
print("save_timer still active?", w._save_timer.isActive())

print()
print("=== (b) todo 页的 320ms singleShot 在页面被销毁后触发 ===")
w2 = MainWindow()
w2.show()
pump(150)
w2.go(2)
pump(200)
todo = w2.todo_page
print("todo page:", type(todo).__name__)
# 造一个任务并触发 _toggle（内部会 QTimer.singleShot(320, self.refresh)）
w2.data.tasks = [core.Task(id="t1", text="x", deadline="2026-01-01")]
todo.set_data(w2.data)
todo._toggle(w2.data.tasks[0])
print("scheduled singleShot refresh; now rebuild theme (page deleted) ...")
w2.toggle_theme()
pump(500)
print("survived")

print()
print("=== (c) 隐藏页的 1s 定时器 ===")
w3 = MainWindow()
w3.show()
pump(150)
w3.go(2)
pump(150)
from PySide6.QtCore import QTimer  # noqa: E402
timers = [(t, t.parent().objectName() or type(t.parent()).__name__, t.isActive(), t.interval())
          for t in w3.findChildren(QTimer)]
for t, owner, active, interval in timers:
    print(f"  timer interval={interval:6d} active={active} parent={owner}")
