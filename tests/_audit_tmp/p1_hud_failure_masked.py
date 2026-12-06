"""Probe 1: does a FAILED OCR download get reported as success?

Drives the real OcrDownloadHud -> _Worker -> EnvInstaller path with a stubbed
EnvInstaller.run that fails, and inspects the resulting UI state.
"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from campus_planner import ocr_download_ui, ocr_env  # noqa: E402


def fake_run(self):
    # emulate EnvInstaller.run() failure path: on_error() then return False
    self.on_error("模拟下载失败：网络错误")
    return False


ocr_env.EnvInstaller.run = fake_run

app = QApplication.instance() or QApplication([])
win = QWidget()
hud = ocr_download_ui.OcrDownloadHud(win)

fired = []
hud.succeeded.connect(lambda: fired.append("succeeded"))

hud.start()

QTimer.singleShot(1500, app.quit)
app.exec()

print("ball._state       =", hud.ball._state)
print("panel stage text  =", hud.panel.stage_label.text())
print("panel file text   =", hud.panel.file_label.text())
print("succeeded emitted =", fired)
print("EXPECT: ball._state == 'error' and stage contains '下载失败'")
