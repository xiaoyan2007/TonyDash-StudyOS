"""P13: 真实主窗口流程下的 QThread 生命周期：
  (1) 词典页(索引5)有后台查词线程时切主题 → 页面被 deleteLater → 线程仍在跑 → abort
  (2) 关窗时同样。

机制依据：
  campus_planner/labkit/ui/media.py:87-202 —— LookupWorker/TranslateWorker/SaveWorker/
  AudioFetchWorker 都是 QThread 子类，run() 里做阻塞工作，quit() 对它们无效。
  campus_planner/pages/wordbook.py:119-144 —— 外壳只 quit+wait(1000) 了 _worker/_save_worker，
  _trans_worker 完全没处理；wait 超时后异常被吞掉。
  campus_planner/main.py:637-640 —— 随后 w.setParent(None); w.deleteLater() → 线程被销毁。
  campus_planner/main.py:1113-1132 —— closeEvent 同样只 stop()，随后窗口销毁。

用法: python tests/_audit_tmp/p13_app_thread.py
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
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)


class SlowWorker(QThread):
    """和 labkit 的 LookupWorker 一样：QThread 子类，run() 里阻塞。"""

    def run(self):
        time.sleep(30)


MODE = sys.argv[1] if len(sys.argv) > 1 else "theme"

w = MainWindow()
w.show()
pump(150)

w.go(5)          # 词典查询页
pump(200)
shell = w._page_objs[5]
page = shell._page
print("page:", type(page).__name__)

worker = SlowWorker(page)
page._worker = worker
worker.start()
time.sleep(0.2)
print("worker running:", worker.isRunning())

if MODE == "theme":
    print(">>> toggle_theme() 触发页面重建")
    w.toggle_theme()
    pump(400)
    print("still alive?")
else:
    print(">>> close() 关窗")
    w.close()
    pump(400)
    print("still alive?")

print("END OF SCRIPT")
