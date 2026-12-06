"""Probe 3b (fixed): thread affinity of a plain-python lambda connected to a
worker-thread signal, mirroring ocr_download_ui.py:270-283.
"""
import os
import sys
import threading

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)

from PySide6.QtCore import QObject, QThread, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402


class Worker(QObject):
    progress = Signal(int, int)
    finished = Signal()

    def run(self):
        for i in range(1, 4):
            self.progress.emit(i * 10, 100)
        self.finished.emit()


app = QApplication.instance() or QApplication([])
gui_tid = threading.get_ident()

win = QWidget()
worker = Worker()
thread = QThread(win)
worker.moveToThread(thread)
seen = {}


def on_progress(d, t):
    seen["tid"] = threading.get_ident()


worker.progress.connect(on_progress)
worker.finished.connect(thread.quit)
thread.started.connect(worker.run)
thread.start()

thread.wait(3000)   # let the thread finish its work
app.processEvents()

print("GUI thread id          :", gui_tid)
print("signal handler thread  :", seen.get("tid"))
print("handler ran in GUI thr :", seen.get("tid") == gui_tid)
print("=> same  = DIRECT connection, lambda runs in the WORKER thread (unsafe)")
print("   diff  = queued connection, lambda runs in the GUI thread (safe)")
