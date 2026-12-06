"""P6: 主窗口级联问题探针。

1) Home 页按 ← / →：_key_week 允许 index 0，_on_week 会改 self.week，
   但 HomePage 自己用 core.current_week 渲染周次 → 侧栏周次与主页周次不一致？
   同时 _on_week 会懒构造整个课程表页面（副作用）。
2) _save_now 只捕获 OSError：非 OSError 异常逃出槽 → 状态不刷新、后续保存中断？
3) closeEvent 里最后一次 save_data 的 OSError 被静默吞掉 → 数据丢失无提示。
4) 反复切主题 / 导航后：重复连接、孤儿 QObject、定时器数量增长。
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import QTimer  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)

print("=== 1) Home 页按左右方向键 ===")
w.go(0)
pump(80)
print("page index =", w.stack.currentIndex())
print("before: main.week =", w.week, "| sidebar =", w.week_line.text())
print("schedule page built before? ", w._page_built[1])

# 直接调用 _key_week（等价于方向键）
w._key_week(1)
pump(60)
print("after Right: main.week =", w.week, "| sidebar =", w.week_line.text())
print("schedule page built after? ", w._page_built[1], "  <-- 副作用：懒构造课程表页")
w.go(0)
pump(80)
print("home week chip text =", w.home_page.week_chip.text())

print()
print("=== 2) _save_now 遇到非 OSError 异常 ===")
orig_save = core.save_data


def boom_nonos(data, path=None):
    raise ValueError("序列化失败（非 OSError）")


core.save_data = boom_nonos
w.data.courses = []
try:
    w._save_now()
    print("_save_now returned normally (no exception escaped)")
except Exception as exc:  # noqa: BLE001
    print("EXCEPTION escaped _save_now:", type(exc).__name__, exc)
finally:
    core.save_data = orig_save

print()
print("=== 3) closeEvent 里 save 失败被吞掉 ===")
saved = {}


def boom_os(data, path=None):
    raise OSError("磁盘只读")


core.save_data = boom_os
try:
    w.close()
    pump(50)
    print("close() completed without raising (save failure silently swallowed)")
except Exception as exc:  # noqa: BLE001
    print("close raised:", exc)
finally:
    core.save_data = orig_save
print("saved-callback saw:", saved)

print()
print("=== 4) 反复切主题后的连接 / 对象数 ===")
w2 = MainWindow()
w2.show()
pump(120)


def counts():
    from PySide6.QtCore import QObject
    from PySide6.QtWidgets import QWidget
    return (len(QObject.allObjects() if hasattr(QObject, "allObjects") else []),
            len([o for o in w2.findChildren(QWidget)]),
            len([o for o in w2.findChildren(QTimer)]))


w2.go(1); pump(60)
w2.go(2); pump(60)
print("baseline:", counts())
for i in range(6):
    w2.toggle_theme()
    pump(120)
    w2.go(0 if i % 2 else 1)
    pump(40)
print("after 6 theme toggles:", counts())
print("page_built =", w2._page_built)
