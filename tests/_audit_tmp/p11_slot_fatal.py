"""P11: PySide6 6.12 里「槽函数抛出未捕获异常」的行为：是否会终止进程？
用于给「resizeEvent 里的 RuntimeError」定级。

用法: python tests/_audit_tmp/p11_slot_fatal.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from PySide6.QtCore import QTimer  # noqa: E402


def boom():
    raise RuntimeError("slot boom")


QTimer.singleShot(0, boom)
try:
    pump(200)
    print("event loop still running after slot exception")
except Exception as exc:  # noqa: BLE001
    print("exception propagated out of pump():", type(exc).__name__, exc)

print("reached end of script -> process survived")
