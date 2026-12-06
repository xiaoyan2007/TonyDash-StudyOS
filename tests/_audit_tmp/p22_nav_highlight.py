"""P22: 导航高亮的路径依赖 —— 从不同页面进入「导入课表」(4) 时侧栏高亮不一致。
main.py:505-506  for i, b in enumerate(self.nav_buttons): b.setChecked(self.nav_targets[i] == index)
nav_targets = [0,1,2,3,5,6,7] 里没有 4 ⇒ 索引 4 时全部 setChecked(False)。

用法: python tests/_audit_tmp/p22_nav_highlight.py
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
pump(120)

labels = ["主页", "课程表", "待办", "期末考试", "词典查询", "单词本", "设置"]


def state(tag):
    checked = [labels[i] for i, b in enumerate(w.nav_buttons) if b.isChecked()]
    print(f"{tag:28s} -> checked={checked}")


w.go(0)
pump(40)
state("page 0 (主页)")
w.go(4)
pump(40)
state("page 4 (导入) from 主页")
w.go(1)
pump(40)
state("page 1 (课程表)")
w.go(4)
pump(40)
state("page 4 (导入) from 课程表")
w.go(0)
pump(40)
state("page 0 again")
print()
print("=> 从课程表进导入页：侧栏仍高亮「课程表」（子页继承，合理）")
print("=> 从主页进导入页：侧栏一个都不高亮（位置感丢失，且与上一条不一致）")
print("done")
