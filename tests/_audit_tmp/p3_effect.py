"""P3: 页面淡入动画结束后，page.graphicsEffect() 是否是已删除的对象。

背景：campus_planner/main.py:523-540 `_animate_page_in` 里
    effect = QGraphicsOpacityEffect(page)
    page.setGraphicsEffect(effect)
    anim.finished.connect(_cleanup)   # _cleanup: e.deleteLater()
动画结束把 effect 删了，但 page 仍然 setGraphicsEffect(effect)。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ROOT, make_app, pump  # noqa: E402

sys.path.insert(0, str(ROOT))

app = make_app()
from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

w.go(1, animate=True)
pump(60)
page = w._page_objs[1]
eff = page.graphicsEffect()
print("effect after animate start :", eff, "opacity=", eff.opacity() if eff else None)

pump(700)   # 动画 260ms 结束 -> _cleanup -> effect.deleteLater()
print("effect after anim finished :", page.graphicsEffect())
try:
    e = page.graphicsEffect()
    print("opacity now =", e.opacity())
except Exception as exc:
    print("!! accessing effect raised:", type(exc).__name__, exc)

# 再 paint 一次，看 Qt 是否抱怨
try:
    w.repaint()
    pump(50)
    print("repaint after finished: OK")
except Exception as exc:
    print("!! repaint raised:", type(exc).__name__, exc)

# 反复切页 + 动画，统计 effect 悬挂数量
print()
print("=== repeated animate ===")
for i in range(5):
    w.go(0, animate=True)
    pump(400)
    w.go(1, animate=True)
    pump(400)
print("done; current page effect =", w._page_objs[1].graphicsEffect())
