"""P19:
(A) 侧栏在「导入课表」子页(索引4)全部取消选中 —— 用户失去位置感。
(B) exams.refresh_requested 接到了 MainWindow._sync_chrome(只刷新侧栏)，
    没有触发页面自己的 _render_list()，考试卡片状态过期。
(C) 状态翻转那一拍 _tick() 直接 return，倒计时不更新。

用法: python tests/_audit_tmp/p19_nav_exam_refresh.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(120)

print("=== (A) 导入子页(4)的侧栏选中状态 ===")
w.go(1)
pump(60)
print("page1 checked:", [b.isChecked() for b in w.nav_buttons])
w.go(4)
pump(60)
print("page4 checked:", [b.isChecked() for b in w.nav_buttons],
      "| nav_targets:", w.nav_targets)
print("=> 导入页没有任何导航按钮被选中:", not any(b.isChecked() for b in w.nav_buttons))

print()
print("=== (B) 考试状态翻转后卡片是否重绘 ===")
w.go(3)
pump(120)
page = w._page_objs[3]

# 造一场「正在考」的考试
now = datetime.now()
ex = core.Exam(id="probe1", name="probe-exam", date=now.strftime("%Y-%m-%d"),
               start_time=(now - timedelta(minutes=10)).strftime("%H:%M"),
               duration=60)
w.data.exams = [ex]
page.set_data(w.data)
pump(60)

renders = {"n": 0}
orig = page._render_list


def counted():
    renders["n"] += 1
    return orig()


page._render_list = counted
chips_before = [c.text() for c in page.findChildren(type(page.list_host))] if False else None

# 把 _last_status 改成错的，模拟"状态翻转"
page._last_status = "stale"
before_cd = page.cd_days.text()
before_cap = page.cd_caption.text()
page._tick()
pump(60)
print("renders after _tick():", renders["n"], "(0 => 卡片列表没重绘)")
print("cd_days before/after:", before_cd, "/", page.cd_days.text())
print("cd_caption before/after:", before_cap, "/", page.cd_caption.text())
print("refresh_requested -> MainWindow._sync_chrome only (main.py:308)")

print()
print("=== (C) 状态翻转后卡片上的状态文字是否还是旧值 ===")
# 找到卡片里的状态 chip 文本
from PySide6.QtWidgets import QLabel  # noqa: E402
labels = [l.text() for l in page.findChildren(QLabel) if l.text()]
print("labels containing 状态词:", [t for t in labels if t in ("未开始", "进行中", "已结束", "待考", "已完成")])
print("done")
