"""Probe 4: QThread destroyed/left running on shutdown?

ocr_download_ui.shutdown() does thread.quit() + thread.wait(3000).  quit() only
exits the thread's event loop *after* the current slot returns, so a worker
blocked in a network read keeps running -> the QThread is destroyed while
running (Qt warning + crash risk), and the _Worker QObject is never
deleteLater()'d (leak).

Drives the real OcrDownloadHud with a slow installer.
"""
import os
import sys
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from campus_planner import ocr_download_ui, ocr_env  # noqa: E402


def slow_run(self):
    time.sleep(6)          # simulates a blocking download
    self.on_error("cancelled?")
    return False


ocr_env.EnvInstaller.run = slow_run

app = QApplication.instance() or QApplication([])
win = QWidget()
hud = ocr_download_ui.OcrDownloadHud(win)
hud.start()

# let the thread start
t0 = time.monotonic()
while not (hud._thread and hud._thread.isRunning()) and time.monotonic() - t0 < 3:
    app.processEvents()
    time.sleep(0.02)

app.processEvents()
print("thread running before shutdown:", hud._thread.isRunning())
hud.shutdown()
print("thread running after shutdown :", hud._thread.isRunning())
print("worker object still alive     :", hud._worker is not None)
print("=> 'True' after shutdown means the QThread is still running when the")
print("   window is destroyed (QThread: Destroyed while thread is still running)")

QTimer.singleShot(100, app.quit)
app.exec()
