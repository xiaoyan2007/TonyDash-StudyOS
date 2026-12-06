"""P10: 悬空 Toast 在真实事件循环里触发 resizeEvent → 未捕获 RuntimeError 是否让应用退出？

用法: python tests/_audit_tmp/p10_toast_eventloop.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import QTimer  # noqa: E402
from campus_planner import theme, widgets  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)

print("=== A) Toast 自动隐藏后 _toast 变成悬空指针 ===")
w.toast("测试提示", "ok")
pump(200)
pump(3000)   # > 2600ms → 自动隐藏 → fade finished → deleteLater
print("host._toast still set?", w._toast._toast is not None)
try:
    w._toast._toast.objectName()
    print("still alive")
except RuntimeError as exc:
    print("DANGLING:", exc)

print()
print("=== B) 事件循环里 resize（真实场景：拖动窗口/最大化） ===")
state = {"crashed": False}


def do_resize():
    try:
        w.resize(w.width() + 25, w.height())
        print("resize() ok")
    except Exception as exc:  # noqa: BLE001
        state["crashed"] = True
        print("resize raised:", type(exc).__name__, exc)


QTimer.singleShot(0, do_resize)
pump(300)
print("state:", state)

print()
print("=== C) 重复若干次，检查是否稳定 ===")
errs = 0
for i in range(4):
    QTimer.singleShot(0, lambda i=i: w.resize(w.width() + (20 if i % 2 else -20), w.height()))
    pump(120)
print("done, app alive =", app is not None)

print()
print("=== D) Toast._fade finished 连接累积 ===")
t2 = widgets.Toast("hello", "ok", w)
try:
    print("receivers before:", t2._fade.receivers("finished"))
except Exception as exc:  # noqa: BLE001
    print("count failed:", exc)
for _ in range(5):
    t2.hide_animated()
try:
    print("receivers after 5 hide_animated:", t2._fade.receivers("finished"))
except Exception as exc:  # noqa: BLE001
    print("count failed:", exc)

print()
print("=== E) ToastHost.show_message 对已销毁 toast 调 deleteLater 是否被吞掉 ===")
host = widgets.ToastHost(w)
host.show_message("first", "ok")
pump(200)
pump(3000)
try:
    host.show_message("second", "ok")
    print("show_message after auto-hide: OK")
except Exception as exc:  # noqa: BLE001
    print("show_message raised:", type(exc).__name__, exc)
