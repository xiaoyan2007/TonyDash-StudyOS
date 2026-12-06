"""Probe 3c: which thread executes the plain-lambda slot of a worker signal?

Mirrors ocr_download_ui.py:277-278:
    self._worker.progress.connect(lambda d, t: self.ball.set_progress(...))
The receiver is a plain Python function (no QObject context), so PySide6 cannot
queue it to the GUI thread -> it runs in the emitting (worker) thread and then
touches a QWidget from a non-GUI thread.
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
        print("worker.run() thread id :", threading.get_ident())
        self.progress.emit(50, 100)
        self.finished.emit()


app = QApplication.instance() or QApplication([])
gui_tid = threading.get_ident()
print("GUI thread id           :", gui_tid)

win = QWidget()
worker = Worker()
thread = QThread(win)
worker.moveToThread(thread)
seen = {}

worker.progress.connect(lambda d, t: seen.setdefault("tid", threading.get_ident()))
worker.finished.connect(thread.quit)
thread.started.connect(worker.run)
thread.start()
thread.wait(3000)
app.processEvents()

print("lambda ran in thread    :", seen.get("tid"))
print("lambda thread == GUI    :", seen.get("tid") == gui_tid)
print("=> False  => the lambda executes in the WORKER thread while touching")
print("           a QWidget: thread-unsafe (Qt only guarantees GUI access")
print("           from the main thread).")
