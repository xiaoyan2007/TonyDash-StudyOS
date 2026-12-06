"""Probe 7b: does dropping the os.add_dll_directory() handle remove the directory
from the DLL search path?

Method: register a private dir with os.add_dll_directory(), then load a DLL BY
NAME with winmode=LOAD_LIBRARY_SEARCH_USER_DIRS only.  With only USER_DIRS the
loader may look exclusively in AddDllDirectory-registered dirs, so success proves
the dir is registered and failure proves it was removed when the handle died.

ocr_env.activate_runtime() discards the handle:
    os.add_dll_directory(s)          # return value dropped
    os.add_dll_directory(capi)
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
tmp = Path(tempfile.mkdtemp(prefix="dllprobe3_"))
name = "zzprobe_9f3a.dll"
shutil.copy2(SRC, tmp / name)

USER_DIRS = 0x0400  # LOAD_LIBRARY_SEARCH_USER_DIRS


def load_by_name():
    try:
        ctypes.WinDLL(name, winmode=USER_DIRS)
        return "LOADED"
    except OSError as exc:
        return f"FAILED({exc.__class__.__name__}: {exc})"


os.add_dll_directory(str(tmp))          # handle discarded, exactly like ocr_env
gc.collect()

print("after discarded handle:", load_by_name())

h = os.add_dll_directory(str(tmp))
print("with handle alive     :", load_by_name())
del h
gc.collect()
print("after handle GC'd     :", load_by_name())

shutil.rmtree(tmp, ignore_errors=True)
print()
print("EXPECT: with handle alive = LOADED, after GC = FAILED")
