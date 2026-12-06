import sys; sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication.instance() or QApplication([])

from campus_planner import core, widgets
from campus_planner.main import MainWindow

# 造一个真主窗口太重，直接测 ToastHost + resize 路径
errors = []
_parent = widgets.QWidget(); _parent.resize(400,300)
host = widgets.ToastHost(_parent)
# 模拟主窗口 resize 事件里的旧写法
for i in range(5):
    host.show_message(f"提示{i}", "ok")
    try:
        # 旧写法：直接摸 _toast._toast
        if host._toast is not None:
            host._toast.hide_animated()
    except RuntimeError as e:
        errors.append(f"旧写法崩了: {e}")
    try:
        host.hide_current()
    except RuntimeError as e:
        errors.append(f"新写法崩了: {e}")
print("errors =", errors)

# 真窗口 resize
win = MainWindow()
win.show()
for i in range(5):
    win.toast(f"提示{i}", "ok")
    win.resize(1200 + i * 20, 800)
    app.processEvents()
print("resize 无异常")

# closeEvent：保存失败要弹窗
print("=== F3-ui 关窗保存失败 ===")
import campus_planner.main as m
orig_save = core.save_data
def boom(data, path=None):
    raise OSError("磁盘只读")
core.save_data = boom
try:
    win2 = MainWindow()
    win2.show()
    ev = None
    from PySide6.QtGui import QCloseEvent
    ev = QCloseEvent()
    # 拦截 ask_confirm，记录调用
    orig_confirm = widgets.ask_confirm
    calls = []
    def fake_confirm(parent, title, text, ok_label="删除", danger=True):
        calls.append((title, text))
        return False   # 用户选择「取消关闭」
    widgets.ask_confirm = fake_confirm
    win2.closeEvent(ev)
    print("ask_confirm 调用次数 =", len(calls))
    if calls:
        print("标题 =", calls[0][0])
        print("正文 =", calls[0][1].replace("\n", " | "))
    print("事件是否被 ignore（未关闭）=", ev.isAccepted() == False)
    widgets.ask_confirm = orig_confirm
finally:
    core.save_data = orig_save
