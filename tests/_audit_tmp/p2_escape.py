"""P2: 状态栏 / OCR 提示里的字面量 "\\n"。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ROOT, make_app, pump  # noqa: E402

sys.path.insert(0, str(ROOT))

app = make_app()
from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

w._render_status()
txt = w.status_label.text()
print("status_label repr =", repr(txt))
print("contains literal backslash-n =", "\\n" in txt)
print("contains real newline =", "\n" in txt)
print("label wordWrap =", w.status_label.wordWrap())

src = (ROOT / "campus_planner" / "main.py").read_text(encoding="utf-8").splitlines()
for n in (561, 1080, 1090):
    print(f"source line {n}:", repr(src[n - 1]))
