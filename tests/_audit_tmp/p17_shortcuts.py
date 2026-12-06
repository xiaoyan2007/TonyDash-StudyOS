"""P17: 快捷键映射实测（Ctrl+1..5 / Ctrl+N / ← →）与页面索引的一致性。
映射预期（按页面顺序 0主页 1课程表 2待办 3期末考试 4导入 5词典 6单词本 7设置）：
  Ctrl+1→0  Ctrl+2→1  Ctrl+3→2  Ctrl+4→3  Ctrl+5→?  Ctrl+N→新建当前页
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
print("=== Ctrl+N 在各页的行为 ===")
for idx in range(8):
    w.go(idx)
    pump(60)
    before = w.stack.currentIndex()
    try:
        w._new_current()
        pump(60)
        print(f"  page {before}: _new_current -> currentIndex now {w.stack.currentIndex()}")
    except Exception as exc:  # noqa: BLE001
        print(f"  page {before}: _new_current raised {type(exc).__name__}: {exc}")

print()
print("=== ← → 在各页的行为 ===")
for idx in range(8):
    w.go(idx)
    pump(60)
    w.week = 5
    before = w.week
    w._key_week(1)
    pump(40)
    print(f"  page {idx}: week {before} -> {w.week} (changed: {w.week != before})")
