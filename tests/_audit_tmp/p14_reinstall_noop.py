"""Probe: 「重新下载安装组件」在 marker 存在时是彻底的空操作。"""
import sys, tempfile, shutil, os
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from campus_planner import ocr_env

tmp = Path(tempfile.mkdtemp(prefix="reinstall_"))
orig = ocr_env.RUNTIME_DIR
ocr_env.RUNTIME_DIR = tmp / "ocr_runtime"
(tmp / "ocr_runtime").mkdir(parents=True, exist_ok=True)
# 模拟「已安装但组件损坏/文件被删」：只有 marker，没有实际的包
(tmp / "ocr_runtime" / ocr_env.MARKER).write_text('{"installed": ["x.whl"]}', encoding="utf-8")

calls = []
orig_build = ocr_env.build_plan
def fake_build_plan():
    calls.append("build_plan")
    raise AssertionError("重新安装时不应该重新下载")
ocr_env.build_plan = fake_build_plan

inst = ocr_env.EnvInstaller()
ok = inst.run()
print("installer.run() ->", ok)
print("build_plan 被调用次数:", len(calls))
print("marker 仍在:", (tmp / "ocr_runtime" / ocr_env.MARKER).is_file())
print("runtime 目录内容:", sorted(p.name for p in (tmp / "ocr_runtime").iterdir()))
print("=> 结论: marker 存在时 run() 直接返回 True，'重新下载安装组件' 不下载、不解压、不修复任何东西")
ocr_env.build_plan = orig_build
ocr_env.RUNTIME_DIR = orig
shutil.rmtree(tmp, ignore_errors=True)
