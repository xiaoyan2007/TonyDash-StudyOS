"""P1: 首页「上手清单」关闭后是否真的写盘。

复现步骤：
1. 启动 MainWindow（沙箱 APPDATA）。
2. 找到 HomePage 的「不再显示上手清单」按钮并点击。
3. 等 600ms 让去抖保存触发，再重新 core.load_data() 读盘。
4. 检查 settings.checklist_dismissed 是否为 True。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ROOT, make_app, pump  # noqa: E402

sys.path.insert(0, str(ROOT))

app = make_app()
from PySide6.QtWidgets import QApplication  # noqa: E402

from campus_planner import core, theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(200)

print("data_path =", core.data_path())
home = w.home_page
print("checklist visible before =", home.checklist_card.isVisible())

# 找「不再显示上手清单」的关闭按钮：checklist_card 头部的 ghost icon 按钮
close_btn = None
for b in home.checklist_card.findChildren(type(home.start_button)):
    if b is home.start_button:
        continue
    if b.toolTip() == "不再显示上手清单":
        close_btn = b
        break
print("close button found =", close_btn is not None)
if close_btn is None:
    # 退而求其次：直接调用槽
    print("!! 找不到关闭按钮")
else:
    close_btn.click()
    pump(100)
    print("in-memory checklist_dismissed =", w.data.settings.checklist_dismissed)
    print("checklist visible after click =", home.checklist_card.isVisible())
    print("save_timer active =", w._save_timer.isActive())
    pump(900)   # 等去抖保存
    print("save_timer active after wait =", w._save_timer.isActive())

reloaded = core.load_data()
print("ON DISK checklist_dismissed =", reloaded.settings.checklist_dismissed)
print("file exists =", core.data_path().exists())
print("RAW:", core.data_path().read_text(encoding="utf-8")[:600] if core.data_path().exists() else "-")
