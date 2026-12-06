"""P24: 待办页完成一项后 320ms 的 QTimer.singleShot(self.refresh) 在切主题删页后触发
=> 对已删除的 C++ 对象调用 refresh() -> RuntimeError（槽异常）。

证据：
  pages/todo.py:493  QTimer.singleShot(320, self.refresh)
  main.py:637-640    切主题时 w.setParent(None); w.deleteLater()

用法: python tests/_audit_tmp/p24_todo_single_shot_after_delete.py
"""
from __future__ import annotations

import sys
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

w.go(2)
pump(120)
todo = w._page_objs[2]

task = core.Task(id="t1", text="probe-task", done=False)
w.data.tasks = [task]
todo.set_data(w.data)
pump(60)

print("cards:", len(todo.findChildren(type(todo.list_host))) if False else "n/a")
# 触发 _toggle（完成一项）—— 它会 post 一个 320ms 的 singleShot(refresh)
todo._toggle(task)
pump(30)
print("after _toggle: singleShot posted")

# 立刻切主题：页面被 deleteLater
w.toggle_theme()
pump(1200)   # 等 deleteLater 真正生效 + singleShot 到期
print("page 2 rebuilt?", w._page_built[2])
print("done (如果上面出现 RuntimeError / 'Internal C++ object' 就是命中)")
