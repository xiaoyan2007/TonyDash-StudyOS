"""审计探针的公共引导：离屏 Qt + 沙箱 APPDATA。

只允许在 tests/_audit_tmp 下写文件；APPDATA 指向沙箱目录，绝不碰真实用户数据。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent          # D:/Deskface/软件开发
SANDBOX = HERE / "_appdata"

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SANDBOX.mkdir(parents=True, exist_ok=True)
os.environ["APPDATA"] = str(SANDBOX)
os.environ["LOCALAPPDATA"] = str(SANDBOX)
os.environ["TEMP"] = str(SANDBOX)
os.environ["TMP"] = str(SANDBOX)
# 词库存储也用沙箱
os.environ.setdefault("CAMPUS_WORD_DIR", str(SANDBOX / "worddata"))

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402


def make_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
        app.setStyle("Fusion")
    return app


def pump(ms: int = 60) -> None:
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
