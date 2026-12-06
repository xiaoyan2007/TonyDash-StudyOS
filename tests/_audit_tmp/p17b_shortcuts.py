"""P17b: 快捷键映射实测（Ctrl+1..5 / ← →），并检查 _new_current 触发的对话框目标页。
不真正弹窗：用猴补丁替换 new_course / new_exam。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)


def press_ctrl(key):
    ev = QKeyEvent(QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.ControlModifier)
    QApplication.sendEvent(w, ev)
    pump(80)


for key, name in [(Qt.Key.Key_1, "Ctrl+1"), (Qt.Key.Key_2, "Ctrl+2"),
                  (Qt.Key.Key_3, "Ctrl+3"), (Qt.Key.Key_4, "Ctrl+4"),
                  (Qt.Key.Key_5, "Ctrl+5")]:
    press_ctrl(key)
    print(f"{name} -> page index {w.stack.currentIndex()}")

print()
print("=== _new_current 目标（猴补丁，不弹窗） ===")
calls = []
w.new_course = lambda pref=None: calls.append("new_course")
w.new_exam = lambda: calls.append("new_exam")
for idx in range(8):
    w.go(idx)
    pump(60)
    calls.clear()
    w._new_current()
    pump(40)
    print(f"  page {idx}: {calls or 'no dialog'}")

print()
print("=== ← → 在各页的行为（week 变化 / 是否建页） ===")
for idx in range(8):
    w.go(idx)
    pump(60)
    w.week = 5
    built_before = list(w._page_built)
    w._key_week(1)
    pump(40)
    newbuilt = [i for i in range(8) if w._page_built[i] and not built_before[i]]
    print(f"  page {idx}: week 5 -> {w.week} | newly built pages: {newbuilt}")
