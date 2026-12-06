"""Probe: lab_ocr.recognize_many 只在子进程结束后才解析 PROGRESS 行 → 进度不是实时的。
子进程在写出 PROGRESS 行时把自己的时间戳也写进文本里，父进程收到的时刻与之比较。"""
import sys, time, json
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner import lab_ocr

T0 = time.monotonic()
events = []
def progress(state):
    events.append((time.monotonic() - T0, state.text))

fake = Path("tests/_audit_tmp/fake_runner.py")
fake.write_text('''
import json, sys, time
T0 = time.monotonic()
for i in range(4):
    sys.stderr.write("PROGRESS " + json.dumps({"percent": (i+1)*20,
        "text": "emitted_at=%.3f" % (time.monotonic() - T0)}) + "\\n")
    sys.stderr.flush()
    time.sleep(0.6)
sys.stdout.write(json.dumps({"ok": True, "results": []}))
''', encoding="utf-8")

lab_ocr.runner_script = lambda: fake.resolve()
lab_ocr.status = lambda refresh=False: (True, "ok")
img = Path("tests/_audit_tmp/page.png")
res = lab_ocr.recognize_many([img], progress=progress)
total = time.monotonic() - T0
print("总耗时 %.2fs" % total)
for ts, text in events:
    emitted = float(text.split("=")[1])
    print("   子进程写出时刻 t=%.2fs -> 父进程收到回调 t=%.2fs  (延迟 %.2fs)" % (emitted, ts, ts - emitted))
