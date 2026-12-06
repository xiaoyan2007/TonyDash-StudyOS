"""P23: 主页(索引0)按 ← / → 时：
 - MainWindow.week 变了、左栏周次变了
 - 但 HomePage 自己算的 week_chip 没变（两套周次来源）
 - 并且 _on_week 会顺带把课程表页(1)构建出来（属性访问即建页）

证据：
  main.py:1019-1027 _key_week 允许 currentIndex in (0,1)
  main.py:746-749  _on_week -> self.schedule_page.set_data(...)  (schedule_page 属性会 _ensure_page(1))
  main.py:334-340  schedule_page property -> _ensure_page(1)
  pages/home.py:362-364 week_chip 用 core.current_week(...) 自己算

用法: python tests/_audit_tmp/p23_home_week_desync.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import make_app, pump  # noqa: E402

app = make_app()

from campus_planner import theme  # noqa: E402
from campus_planner.main import MainWindow  # noqa: E402

theme.apply_global_qss(force=True)
w = MainWindow()
w.show()
pump(150)

home = w._page_objs[0]
print("page 1 built before?", w._page_built[1])
print("main.week =", w.week)
print("sidebar week_line =", w.week_line.text().encode('unicode_escape').decode())
print("home week_chip    =", home.week_chip.text().encode('unicode_escape').decode())
print()

w._key_week(1)      # 相当于按 →
pump(80)
print("--- 按 → 之后（在主页上）---")
print("main.week =", w.week)
print("sidebar week_line =", w.week_line.text().encode('unicode_escape').decode())
print("home week_chip    =", home.week_chip.text().encode('unicode_escape').decode(),
      "  <= HomePage 没跟着变")
print("page 1 built after?", w._page_built[1],
      "  <= 只为改左栏周次把课程表页建出来了")
print("schedule_page.week =", w._page_objs[1].week if w._page_objs[1] else None)
print()
print("=> 同一屏出现两个周次：左栏第 %d 周，主页卡片第 %s 周" %
      (w.week, home.week_chip.text()))
print("done")
