"""Probe 9: two concurrent EnvInstaller runs corrupt each other.

ocr_env.EnvInstaller has no lock.  Both instances use the SAME temp file name
(RUNTIME_DIR/_downloads/<wheel filename>) and extract into the SAME
RUNTIME_DIR.  This probe runs two installers against a stubbed plan whose
download writes slowly, and shows that they write to the same file and that a
truncated/interleaved file breaks the md5 check.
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

work = Path(tempfile.mkdtemp(prefix="ocrconcur_"))
runtime = work / "ocr_runtime"
ocr_env.RUNTIME_DIR = runtime

# build a fake wheel
whl = work / "demo-1.0-py3-none-any.whl"
with zipfile.ZipFile(whl, "w") as z:
    z.writestr("demo/__init__.py", "x = 1\n")
payload = whl.read_bytes()
md5 = hashlib.md5(payload).hexdigest()

spec = ocr_env.WheelSpec("demo", "1.0", whl.name, md5, "http://example", len(payload))


def fake_download(self, spec, dest, done_before, grand_total):
    """Both installers write to the SAME dest path."""
    with open(dest, "wb") as fh:
        for i in range(0, len(payload), 1024):
            fh.write(payload[i:i + 1024])
            time.sleep(0.005)
    return len(payload)


ocr_env.EnvInstaller._download = fake_download
ocr_env.build_plan = lambda: ocr_env.EnvPlan([spec], len(payload))
ocr_env.activate_runtime = lambda: True


def run_install(tag):
    errs = []
    inst = ocr_env.EnvInstaller(on_error=lambda m: errs.append(m))
    ok = inst.run()
    print(f"[{tag}] run() -> {ok}  errors={errs}")


t1 = threading.Thread(target=run_install, args=("A",))
t2 = threading.Thread(target=run_install, args=("B",))
t1.start()
t2.start()
t1.join()
t2.join()

print("runtime tree:")
for p in sorted(runtime.rglob("*")):
    print("   ", p.relative_to(runtime))
print("tmp dir left behind:", (runtime / "_downloads").exists())
shutil.rmtree(work, ignore_errors=True)
