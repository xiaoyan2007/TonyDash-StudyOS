"""P2/P3/P4: 状态栏转义、页面淡入 effect 悬空、考试卡片点击冒泡。"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ROOT, make_app, pump  # noqa: E402

sys.path.insert(0, str(ROOT))

app = make_app()
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

print("=== P2: status_label 文本 ===")
w._render_status()
txt = w.status_label.text()
print("repr =", repr(txt))
print("contains literal backslash-n =", "\\n" in txt)

print()
print("=== P2b: OCR 提示框文本 ===")
print(repr("OCR 组件已安装，但本次启动加载失败。\\n可能是程序文件被安全软件改动。重新下载安装组件吗？"))

print()
print("=== P3: 页面淡入后 page.graphicsEffect() 状态 ===")
w.go(4, animate=True)
pump(50)
page = w._page_objs[4]
eff = page.graphicsEffect()
print("effect right after animate =", eff)
pump(500)   # 等动画结束 -> _cleanup -> effect.deleteLater()
print("effect after anim finished =", page.graphicsEffect())
try:
    print("effect opacity =", page.graphicsEffect().opacity())
except Exception as exc:
    print("!! accessing deleted effect raised:", type(exc).__name__, exc)
print("page still alive =", page is not None)

print()
print("=== P4: ExamCard 点击冒泡 ===")
from campus_planner.pages import exams as exams_mod  # noqa: E402

calls = []
page3 = w.exams_page
w.data.exams = []
w.data.exams.append(core.Exam(id="e1", name="高数", type="期末", credits=3,
                              date="2030-01-01", start_time="09:00",
                              duration=120, location="A101"))
w.data.exams[0].progress = 0
w.go(3)
pump(100)
ep = w.exams_page
card = ep.list_layout.itemAt(0)
print("list item 0 =", card)
found = None
for c in ep.findChildren(exams_mod.ExamCard):
    found = c
print("ExamCard found =", found)
if found is not None:
    # 拦截 edit_exam 信号
    ep.edit_exam.disconnect()
    got = []
    ep.edit_exam.connect(lambda o: got.append(o))
    # 找到卡片里的删除按钮并点它
    del_btn = None
    for b in found.findChildren(type(w.titlebar.theme_btn)):
        if b.toolTip() == "删除":
            del_btn = b
            break
    print("delete btn found =", del_btn is not None)
    if del_btn is not None:
        del_btn.click()
        pump(50)
        print("edit_exam emissions after clicking DELETE button =", len(got))
    else:
        # 直接模拟卡片区域点击
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent, QPointF, Qt
        ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5),
                         Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        found.mouseReleaseEvent(ev)
        pump(50)
        print("edit_exam emissions after clicking CARD BODY =", len(got))
