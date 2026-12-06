"""P7: 真实槽函数里抛异常会怎样？（PySide6 6.12 的未处理异常行为）

关键点：campus_planner/main.py:701-706 `_save_now` 只捕获 OSError。
_save_now 是 QTimer.timeout 的槽。如果抛出别的异常：
  - 是否打印 traceback 后继续运行？
  - 还是整个进程 abort（SIGABRT）？
另外验证 _save_timer 之后是否还工作（定时器是否还活着）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(100)

orig = core.save_data
state = {"calls": 0}


def flaky(data, path=None):
    state["calls"] += 1
    raise ValueError("boom non-OSError")


core.save_data = flaky

print("start save_timer:", w._save_timer.isActive())
w.commit()          # 启动 400ms 去抖
print("after commit, save_timer active:", w._save_timer.isActive())
print("--- waiting for the timer to fire (real slot invocation) ---")
pump(600)

print("save attempts:", state["calls"])
print("process still alive: True")

core.save_data = orig
print("--- after restoring save_data, does the timer still save? ---")
state2 = {"calls": 0}


def ok(data, path=None):
    state2["calls"] += 1
    return orig(data, path)


core.save_data = ok
w.commit()
pump(600)
print("save attempts after fix:", state2["calls"])
print("DONE")
