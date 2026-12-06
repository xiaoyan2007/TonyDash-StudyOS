"""Probe: import_page.ocr_state() 里 _RUNTIME_IMPORT_ERROR 是局部变量，
line 72 的 globals().get() 永远取不到 → “OCR 组件加载失败：...” 的原因被吞掉。"""
import sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.ui import import_page

# 让 activate_runtime 返回 True，且 import rapidocr_onnxruntime 失败
import campus_planner.ocr_env as ocr_env
ocr_env.activate_runtime = lambda: True
sys.modules.pop("rapidocr_onnxruntime", None)

import builtins
real_import = builtins.__import__
def fake_import(name, *a, **k):
    if name == "rapidocr_onnxruntime":
        raise ImportError("DLL load failed for onnxruntime")
    return real_import(name, *a, **k)
builtins.__import__ = fake_import
try:
    ok, why = import_page.ocr_state(refresh=True)
finally:
    builtins.__import__ = real_import

print("ocr_state ->", ok)
print("说明文案  ->", why)
print("包含'组件加载失败'?", "组件加载失败" in why)
print("globals() 里有没有 _RUNTIME_IMPORT_ERROR?", "_RUNTIME_IMPORT_ERROR" in vars(import_page))
