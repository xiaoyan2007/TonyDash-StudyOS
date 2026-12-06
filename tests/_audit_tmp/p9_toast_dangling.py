"""P9: 悬空 Toast 引用 —— Toast 自动隐藏后被 deleteLater，但 ToastHost._toast 仍指向已销毁的 C++ 对象；
MainWindow.resizeEvent (main.py:440-441) 随后调用 self._toast._toast.hide_animated() → RuntimeError。

用法: python tests/_audit_tmp/p9_toast_dangling.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)

print("=== 1) 弹一个 toast，等待它自动消失（2600ms） ===")
w.toast("测试提示", "ok")
pump(100)
t = w._toast._toast
print("toast python wrapper =", t)
try:
    t.objectName()
    print("toast C++ alive? = True")
except RuntimeError as exc:
    print("toast C++ alive? = False ->", exc)

pump(3000)  # 超过 2600ms → _timer → hide_animated → fade finished → deleteLater
try:
    print("after auto-hide: wrapper =", w._toast._toast)
    print("is still valid C++ object? ->", end=" ")
    try:
        w._toast._toast.hide_animated()
        print("YES (no error)")
    except RuntimeError as exc:
        print("NO -> RuntimeError:", exc)
except Exception as exc:  # noqa: BLE001
    print("outer error:", exc)

print()
print("=== 2) 触发窗口 resize → MainWindow.resizeEvent 调用 hide_animated ===")
try:
    w.resize(w.width() + 30, w.height())
    pump(120)
    print("resize() completed without exception")
except RuntimeError as exc:
    print("RuntimeError escaped resizeEvent:", exc)
    traceback.print_exc()

print()
print("=== 3) 重复 resize 观察是否稳定复现 ===")
errs = 0
for i in range(5):
    try:
        w.resize(w.width() + (10 if i % 2 else -10), w.height())
        pump(40)
    except RuntimeError as exc:
        errs += 1
        print("  RuntimeError:", exc)
print("resize errors:", errs)

print()
print("=== 4) 直接调用 hide_animated 时的连接累积 ===")
from campus_planner import widgets  # noqa: E402

host = widgets.ToastHost(w)
t2 = widgets.Toast("hello", "ok", w)
print("receivers before:", t2._fade.receivers(t2._fade.finished))
for _ in range(5):
    t2.hide_animated()
print("receivers after 5 hide_animated calls:", t2._fade.receivers(t2._fade.finished))
