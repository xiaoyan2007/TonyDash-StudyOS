"""Probe 9b: concurrent EnvInstaller race -> real failure modes.

(a) one installer removes the shared _downloads temp dir while the other is
    still downloading into it  -> FileNotFoundError / crash.
(b) one installer reads the other's half-written wheel file for the md5 check
    -> false "校验失败" and a corrupted runtime dir.
"""
import hashlib
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from campus_planner import ocr_env  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="ocrconcur2_"))
runtime = work / "ocr_runtime"
ocr_env.RUNTIME_DIR = runtime

whl = work / "demo-1.0-py3-none-any.whl"
with zipfile.ZipFile(whl, "w") as z:
    z.writestr("demo/__init__.py", "x = 1\n")
payload = whl.read_bytes()
md5 = hashlib.md5(payload).hexdigest()
spec = ocr_env.WheelSpec("demo", "1.0", whl.name, md5, "http://example", len(payload))
ocr_env.build_plan = lambda: ocr_env.EnvPlan([spec], len(payload))
ocr_env.activate_runtime = lambda: True

print("=== case (a): tmp dir removed by the other installer mid-download ===")
state = {"n": 0}


def slow_download(self, spec_, dest, done_before, grand_total):
    state["n"] += 1
    tag = state["n"]
    if tag == 1:
        time.sleep(0.30)          # A is slow
    else:
        time.sleep(0.02)          # B is fast, finishes first and rmtree's tmp
    with open(dest, "wb") as fh:   # <- dest may no longer exist (tmp removed)
        fh.write(payload)
    return len(payload)


ocr_env.EnvInstaller._download = slow_download


def run(tag):
    errs = []
    inst = ocr_env.EnvInstaller(on_error=lambda m: errs.append(m))
    ok = inst.run()
    print(f"[{tag}] run() -> {ok} errors={errs}")


t1 = threading.Thread(target=run, args=("A(slow)",))
t2 = threading.Thread(target=run, args=("B(fast)",))
t1.start()
t2.start()
t1.join()
t2.join()
print("runtime tree after case (a):",
      sorted(str(p.relative_to(runtime)) for p in runtime.rglob("*")))

print()
print("=== case (b): md5 read while the other installer rewrites the file ===")
shutil.rmtree(work, ignore_errors=True)
work = Path(tempfile.mkdtemp(prefix="ocrconcur3_"))
runtime = work / "ocr_runtime"
ocr_env.RUNTIME_DIR = runtime
state["n"] = 0


def racing_download(self, spec_, dest, done_before, grand_total):
    state["n"] += 1
    tag = state["n"]
    half = len(payload) // 2
    with open(dest, "wb") as fh:
        fh.write(payload[:half])
        fh.flush()
        if tag == 1:
            time.sleep(0.25)   # A pauses mid-file; B truncates and writes its own
        fh.write(payload[half:] if tag == 1 else payload)
    return len(payload)


ocr_env.EnvInstaller._download = racing_download
t1 = threading.Thread(target=run, args=("A",))
t2 = threading.Thread(target=run, args=("B",))
t1.start()
t2.start()
t1.join()
t2.join()
print("runtime tree after case (b):",
      sorted(str(p.relative_to(runtime)) for p in runtime.rglob("*")))

shutil.rmtree(work, ignore_errors=True)
