"""P15: 用 labkit 真实的 LookupWorker（QThread 子类）+ 阻塞的 service.lookup 复现
「查词进行中切主题 / 关窗 → QThread: Destroyed while thread is still running → 进程 abort」。

用法: python tests/_audit_tmp/p15_real_lookup_worker.py [theme|close]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402
from campus_planner.labkit.ui.media import LookupWorker  # noqa: E402

theme.apply_global_qss(force=True)


class BlockingService:
    """模拟网络查词阻塞在 service.lookup 里。"""

    def lookup(self, query, use_cache=True, lang="en", on_progress=None):
        time.sleep(30)


MODE = sys.argv[1] if len(sys.argv) > 1 else "theme"

w = MainWindow()
w.show()
pump(150)
w.go(5)
pump(250)
page = w._page_objs[5]._page
print("page:", type(page).__name__)

worker = LookupWorker(BlockingService(), "hello", lang="en", parent=page)
worker.start()
time.sleep(0.3)
print("real LookupWorker running:", worker.isRunning())

if MODE == "theme":
    print(">>> toggle_theme()")
    w.toggle_theme()
    pump(500)
else:
    print(">>> close()")
    w.close()
    pump(500)
print("END OF SCRIPT")
