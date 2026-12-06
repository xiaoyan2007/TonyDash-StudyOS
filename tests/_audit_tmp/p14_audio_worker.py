"""P14: 单词本页(索引6) 的 AudioFetchWorker(QThread) 在切主题时被销毁 → 进程 abort。
AudioPlayback._workers(media.py:220) 里的线程没有 stop()（media.py:267-268 只停播放器），
外壳 wordbook.py:119-144 也不处理 audio._workers。

用法: python tests/_audit_tmp/p14_audio_worker.py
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


class SlowAudioWorker(QThread):
    def run(self):
        time.sleep(30)


w = MainWindow()
w.show()
pump(150)

w.go(6)   # 单词本
pump(300)
shell = w._page_objs[6]
page = shell._page
print("page:", type(page).__name__)
audio = getattr(page, "audio", None)
print("has audio:", audio is not None)

worker = SlowAudioWorker(audio)
audio._workers.append(worker)   # 和 media.py:240-244 一样
worker.start()
time.sleep(0.2)
print("worker running:", worker.isRunning())

print(">>> toggle_theme()")
w.toggle_theme()
pump(400)
print("END OF SCRIPT")
