"""P4: ExamCard 的 mouseReleaseEvent 是否与卡片内的删除/复制按钮冲突。

背景：campus_planner/pages/exams.py:162-165
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_edit(self.exam)
卡片内还有 edit / dup / delete 三个按钮（exams.py:132-140），
点击它们时事件会冒泡到卡片 → 编辑弹窗也会被打开。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ROOT, make_app, pump  # noqa: E402

sys.path.insert(0, str(ROOT))

app = make_app()
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402
from campus_planner.pages import exams as exams_mod  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

w.data.exams = [core.Exam(id="e1", name="高数", type="期末", credits=3,
                           date="2030-01-01", start_time="09:00",
                           duration=120, location="A101")]
w.go(3)
pump(120)

ep = w.exams_page
edits = []
dups = []
dels = []
ep.edit_exam.connect(lambda o: edits.append(o))
ep.duplicate_exam.connect(lambda o: dups.append(o))
ep.delete_exam.connect(lambda o: dels.append(o))

cards = ep.findChildren(exams_mod.ExamCard)
print("ExamCard count =", len(cards))
card = cards[0]

btn_by_tip = {}
for b in card.findChildren(type(w.titlebar.theme_btn)):
    btn_by_tip[b.toolTip()] = b
print("card buttons =", list(btn_by_tip))


def press(widget, pos=None):
    p = QPointF(3.0, 3.0)
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, p, Qt.MouseButton.LeftButton,
                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    widget.mousePressEvent(ev)
    ev2 = QMouseEvent(QEvent.Type.MouseButtonRelease, p, Qt.MouseButton.LeftButton,
                      Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    widget.mouseReleaseEvent(ev2)


print()
print("--- click DELETE button inside card ---")
press(btn_by_tip["删除"])
pump(50)
print("edit_exam  emissions =", len(edits))
print("delete_exam emissions =", len(dels))
print("duplicate_exam emissions =", len(dups))

print()
print("--- click DUPLICATE button inside card ---")
edits.clear(); dels.clear(); dups.clear()
press(btn_by_tip["复制"])
pump(50)
print("edit_exam  emissions =", len(edits))
print("duplicate_exam emissions =", len(dups))
print("delete_exam emissions =", len(dels))

print()
print("--- click card body ---")
edits.clear(); dels.clear(); dups.clear()
press(card)
pump(50)
print("edit_exam  emissions =", len(edits))
