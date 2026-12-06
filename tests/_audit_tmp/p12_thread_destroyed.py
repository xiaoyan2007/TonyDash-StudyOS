"""P12: 查词页后台线程（QThread）在切主题 / 关窗时是否被真正停止。
WordPage 没有自己的 stop()，外壳只 quit+wait(1000) 了 _worker/_save_worker，
而 _trans_worker 完全没处理；QThread.quit() 对已经在 run() 里阻塞执行的
子线程是无效的 —— 线程仍可能在跑，页面被 deleteLater 后触发
"QThread: Destroyed while thread is still running"。

用法: python tests/_audit_tmp/p12_thread_destroyed.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import QThread  # noqa: E402

from campus_planner import theme  # noqa: E402
from campus_planner.pages import wordbook  # noqa: E402

theme.apply_global_qss(force=True)


class SlowWorker(QThread):
    """模拟 labkit 的 LookupWorker/TranslateWorker：run() 里做阻塞工作。"""

    def run(self):
        time.sleep(8)


host = wordbook.WordPageHost()
page = host._page
print("page type:", type(page).__name__)
print("has own stop()? ", hasattr(page, "stop"))

worker = SlowWorker(page)   # 和 labkit 一样 parent=page
worker.start()
time.sleep(0.2)
print("worker running:", worker.isRunning())

print()
print("=== 切主题式重建：外壳 stop() + 旧页 deleteLater ===")
host.sync_theme()          # 内部 stop() -> quit/wait(1000) -> removeWidget -> deleteLater
pump(200)                  # 处理 DeferredDelete
print("old worker still running after sync_theme?", worker.isRunning())

print()
print("=== 让事件循环把 DeferredDelete 真正执行掉 ===")
try:
    pump(300)
    print("pump ok")
except Exception as exc:  # noqa: BLE001
    print("exception:", type(exc).__name__, exc)

print("END OF SCRIPT (如果这里能打印，说明进程没有 abort)")
