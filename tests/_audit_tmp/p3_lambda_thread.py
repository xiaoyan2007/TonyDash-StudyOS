"""Probe 3: is the HUD progress lambda executed in the WORKER thread?

ocr_download_ui.py:277-278 connects worker.progress to a *plain Python lambda*.
In PySide6 a signal connected to a non-QObject callable is invoked DIRECTLY in
the emitting thread, so the lambda (which touches QWidget.ball) would run off
the GUI thread -> undefined behaviour / crash on Windows.

Prints the thread id inside the lambda vs. the GUI thread id.
"""
import os
import sys
import threading

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)

from PySide6.QtCore import QObject, QThread, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


class Emitter(QObject):
    sig = Signal(int)


app = QApplication.instance() or QApplication([])
gui_thread = threading.get_ident()
print("GUI thread id      :", gui_thread)

emitter = Emitter()
worker_thread = QThread()


def run():
    emitter.sig.emit(1)


worker_thread.started.connect(run)
seen = {}
emitter.sig.connect(lambda v: seen.setdefault("tid", threading.get_ident()))
worker_thread.start()
app.processEvents()
worker_thread.quit()
worker_thread.wait(2000)

print("lambda thread id   :", seen.get("tid"))
print("worker thread id   :", threading.get_ident())
print("=> SAME as GUI means DIRECT connection (unsafe); DIFFERENT means queued")
