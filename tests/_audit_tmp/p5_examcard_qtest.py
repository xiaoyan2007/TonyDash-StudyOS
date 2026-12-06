"""P5: ExamCard 点击冒泡 —— 用 QTest 走真实事件派发，检查点击卡片内的
删除/复制按钮时是否 ALSO 触发卡片的 mouseReleaseEvent（打开编辑框）。

campus_planner/pages/exams.py:162-165
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_edit(self.exam)
卡片内还有 edit/dup/delete 三个按钮（exams.py:132-140）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.pages import exams as exams_mod  # noqa: E402

theme.apply_global_qss(force=True)

page = exams_mod.ExamPage()
page.resize(900, 400)
data = core.blank_data()
data.exams = [core.Exam(id="e1", name="高数", type="期末", credits=3,
                        date="2030-01-01", start_time="09:00",
                        duration=120, location="A101")]
page.set_data(data)
page.show()
pump(80)

edits, dups, dels = [], [], []
page.edit_exam.connect(lambda o: edits.append(o))
page.duplicate_exam.connect(lambda o: dups.append(o))
page.delete_exam.connect(lambda o: dels.append(o))

cards = page.findChildren(exams_mod.ExamCard)
print("ExamCard count =", len(cards))
card = cards[0]

btns = {}
for b in card.findChildren(type(card)):
    pass
from campus_planner import widgets  # noqa: E402
for b in card.findChildren(widgets.AppButton):
    btns[b.toolTip()] = b
print("card buttons =", list(btns))


def report(tag):
    print(f"{tag}: edit={len(edits)} dup={len(dups)} del={len(dels)}")


# 1) 点击「删除」按钮
edits.clear(); dups.clear(); dels.clear()
QTest.mouseClick(btns["删除"], Qt.MouseButton.LeftButton)
pump(60)
report("click DELETE button")

# 2) 点击「复制」按钮
edits.clear(); dups.clear(); dels.clear()
QTest.mouseClick(btns["复制"], Qt.MouseButton.LeftButton)
pump(60)
report("click DUPLICATE button")

# 3) 点击「编辑」按钮
edits.clear(); dups.clear(); dels.clear()
QTest.mouseClick(btns["编辑"], Qt.MouseButton.LeftButton)
pump(60)
report("click EDIT button")

# 4) 点击卡片空白处（标题区域）
edits.clear(); dups.clear(); dels.clear()
QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=card.rect().topLeft() + card.rect().center() / 4)
pump(60)
report("click card body")
