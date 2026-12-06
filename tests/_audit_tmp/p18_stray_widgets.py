"""P18: 检查是否有「无父级」控件变成游离顶层窗口（layout bug 类别 4）。
访问所有页面后列出 QApplication.topLevelWidgets() 里既不是主窗口也不是对话框的东西。

用法: python tests/_audit_tmp/p18_stray_widgets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

for idx in range(8):
    w.go(idx)
    pump(120)

tops = QApplication.topLevelWidgets()
print("top-level widgets:", len(tops))
for t in tops:
    if t is w:
        continue
    print("  ", type(t).__name__, repr(getattr(t, "objectName", lambda: "")()),
          "parent=", type(t.parent()).__name__ if t.parent() else None,
          "visible=", t.isVisible())

print()
print("=== 打开各个对话框，看是否有游离控件 ===")
from campus_planner.dialogs import CourseDialog, ExamDialog  # noqa: E402
from campus_planner import core  # noqa: E402

dlg = CourseDialog(w)
dlg.show()
pump(120)
tops2 = QApplication.topLevelWidgets()
for t in tops2:
    if t in (w, dlg):
        continue
    print("  STRAY:", type(t).__name__, repr(t.objectName()),
          "parent=", type(t.parent()).__name__ if t.parent() else None,
          "visible=", t.isVisible())
dlg.close()
pump(80)
print("done")
