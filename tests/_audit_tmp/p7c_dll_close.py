"""Probe 7c: is the _AddedDllDirectory object really collected, and does closing
it change the DLL search path?

Uses weakref to prove collection, and LOAD_LIBRARY_SEARCH_USER_DIRS to prove
whether the directory is still registered.
"""
import ctypes
import gc
import os
import shutil
import sys
import tempfile
import weakref
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "version.dll"
tmp = Path(tempfile.mkdtemp(prefix="dllprobe4_"))
name = "zzprobe_c1d2.dll"
shutil.copy2(SRC, tmp / name)
USER_DIRS = 0x0400


def load_by_name():
    try:
        ctypes.WinDLL(name, winmode=USER_DIRS)
        return "LOADED"
    except OSError as exc:
        return f"FAILED({exc.__class__.__name__})"


h = os.add_dll_directory(str(tmp))
ref = weakref.ref(h)
print("handle type:", type(h), "| has close():", hasattr(h, "close"))
print("load with handle alive:", load_by_name())

h.close()
print("load after explicit close():", load_by_name())

h2 = os.add_dll_directory(str(tmp))
ref2 = weakref.ref(h2)
del h2
gc.collect()
print("collected after del+gc?:", ref2() is None)
print("load after handle GC'd     :", load_by_name())

shutil.rmtree(tmp, ignore_errors=True)
print()
print("If 'load after explicit close' == FAILED, the handle DOES control the")
print("search path, and ocr_env.activate_runtime() dropping it is a real bug.")
