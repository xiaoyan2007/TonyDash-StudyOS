"""Probe: 镜像下载到截断数据时不会回退到第二个镜像（md5 校验在下载循环之外）。"""
import sys, tempfile, shutil, hashlib, zipfile, io
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from campus_planner import ocr_env
import urllib.request

tmp = Path(tempfile.mkdtemp(prefix="mirror_"))
orig_rt = ocr_env.RUNTIME_DIR
ocr_env.RUNTIME_DIR = tmp / "ocr_runtime"

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("demo/__init__.py", "x=1\n")
raw = buf.getvalue()
good_md5 = hashlib.md5(raw).hexdigest()

hits = {"tuna": 0, "pypi": 0}

class FakeResp:
    def __init__(self, data):
        self._d = data
        self.headers = {"Content-Length": str(len(raw))}
    def read(self, n=-1):
        if n and n > 0:
            d, self._d = self._d[:n], self._d[n:]
            return d
        d, self._d = self._d, b""
        return d
    def __enter__(self): return self
    def __exit__(self, *a): return False

def fake_urlopen(req, timeout=None):
    url = req.full_url
    if "tuna" in url:
        hits["tuna"] += 1
        return FakeResp(raw[:len(raw)//2])   # 镜像只给一半
    hits["pypi"] += 1
    return FakeResp(raw)                    # 权威源是好的

urllib.request.urlopen = fake_urlopen

spec = ocr_env.WheelSpec("demo", "1.0", "demo-1.0-py3-none-any.whl", good_md5,
                         "https://files.pythonhosted.org/packages/demo.whl", len(raw))
plan = ocr_env.EnvPlan([spec], len(raw))
ocr_env.build_plan = lambda: plan

inst = ocr_env.EnvInstaller()
try:
    inst._run_inner()
except Exception as e:
    print("安装抛错:", type(e).__name__, e)
print("镜像命中:", hits, " (期望 tuna=1, pypi=1 → 回退)")
print("=> 结论: 截断数据没有触发镜像回退，md5 校验在下载循环之外，直接整次安装失败。")
shutil.rmtree(tmp, ignore_errors=True)
