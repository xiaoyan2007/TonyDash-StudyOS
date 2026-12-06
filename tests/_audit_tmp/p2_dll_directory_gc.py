"""Probe 2: os.add_dll_directory() handle discarded -> DLL dir removed from search path?

ocr_env.activate_runtime() calls os.add_dll_directory(s) and throws the returned
handle away.  CPython removes the directory from the DLL search path when the
handle is garbage collected.  Demonstrated by loading a real DLL from a private
directory with LOAD_LIBRARY_SEARCH_USER_DIRS.
"""
import ctypes
import gc
import os
import shutil
import sys
import tempfile
from pathlib import Path

# a system DLL we can legally copy and load
SRC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "version.dll"
tmp = Path(tempfile.mkdtemp(prefix="dllprobe_"))
dll = tmp / "probe_version.dll"
shutil.copy2(SRC, dll)

LOAD_LIBRARY_SEARCH_USER_DIRS = 0x0400
LOAD_LIBRARY_SEARCH_DEFAULT_DIRS = 0x1000
LOAD_WITH_ALTERED_SEARCH_PATH = 0x8


def try_load():
    try:
        ctypes.WinDLL(str(dll), winmode=LOAD_LIBRARY_SEARCH_USER_DIRS
                       | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)
        return "LOADED"
    except OSError as exc:
        return f"FAILED ({exc.__class__.__name__})"


print("before add_dll_directory      :", try_load())

h = os.add_dll_directory(str(tmp))
print("handle type                   :", type(h).__name__)
print("with handle alive             :", try_load())

del h
gc.collect()
print("after handle GC'd             :", try_load())

# same thing as activate_runtime(): result not kept
os.add_dll_directory(str(tmp))
gc.collect()
print("after add_dll_directory() disc:", try_load())

shutil.rmtree(tmp, ignore_errors=True)
print("EXPECT: 'LOADED' while handle alive, 'FAILED' once the handle is collected")
