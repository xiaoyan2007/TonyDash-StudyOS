"""Probe 7: is the os.add_dll_directory() handle really dropped?

ocr_env.activate_runtime() calls os.add_dll_directory(dir) and does NOT keep
the returned handle.  CPython closes the handle when it is garbage collected,
which removes the directory from the DLL search path.

This probe uses a FRESH dll name (never loaded in this process) so the Windows
loader cache cannot mask the result.
"""
import ctypes
import gc
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "version.dll"
tmp = Path(tempfile.mkdtemp(prefix="dllprobe2_"))
dll = tmp / "zzz_unique_probe_9f3a.dll"
shutil.copy2(SRC, dll)

LOAD_LIBRARY_SEARCH_USER_DIRS = 0x0400
LOAD_LIBRARY_SEARCH_DEFAULT_DIRS = 0x1000


def try_load():
    try:
        ctypes.WinDLL(str(dll), winmode=LOAD_LIBRARY_SEARCH_USER_DIRS
                      | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)
        return "LOADED"
    except OSError as exc:
        return f"FAILED({exc.__class__.__name__})"


print("1) before add_dll_directory      :", try_load())
h = os.add_dll_directory(str(tmp))
print("2) with handle alive             :", try_load())
del h
gc.collect()
print("3) after handle garbage-collected :", try_load())

# what ocr_env.activate_runtime() actually does (result discarded):
os.add_dll_directory(str(tmp))
gc.collect()
print("4) handle discarded (as in code)  :", try_load())

shutil.rmtree(tmp, ignore_errors=True)
print()
print("EXPECT 2)==LOADED and 3)/4)==FAILED  -> the DLL dir leaves the search path")
