"""Windows 快捷方式（``.lnk``）的读写 —— 直接走 COM，不起 PowerShell。

**为什么不用 PowerShell**

实测在这台机器上：

.. code-block:: text

    powershell.exe -NoProfile -Command "..."   冷启动   1371 ms
    再用 WScript.Shell 建一个 .lnk            合计    2162 ms
    直接用 ctypes 调 COM 建同一个 .lnk                   3 ms

设置页的「开机自动启动」开关是在 **GUI 主线程** 上调用的 —— 用 PowerShell
就意味着点一下开关界面要僵住两秒多，用户会直接把它当成卡死。

这里改用 ``ctypes`` 直接调 COM 接口：

- ``CLSID_ShellLink`` / ``IID_IShellLinkW`` → 建与读快捷方式
- ``IID_IPersistFile`` → 从磁盘读写 ``.lnk`` 文件

接口方法按 vtable 下标调用（``IUnknown`` 占前三个）：

===================  ====  ====================================
方法                 下标  说明
===================  ====  ====================================
IShellLinkW          3    GetPath
IShellLinkW          6    GetDescription
IShellLinkW          7    SetDescription
IShellLinkW          8    GetWorkingDirectory
IShellLinkW          9    SetWorkingDirectory
IShellLinkW          10   GetArguments
IShellLinkW          11   SetArguments
IShellLinkW          14   GetShowCmd
IShellLinkW          15   SetShowCmd
IShellLinkW          20   SetPath
IPersistFile         5    Load
IPersistFile         6    Save
===================  ====  ====================================

本模块只在 Windows 上有意义；其它平台直接抛 ``OSError``。
"""
from __future__ import annotations

import ctypes
import os
import threading
from ctypes import HRESULT, POINTER, byref, c_int, c_long, c_void_p, c_wchar_p

#: 快捷方式窗口显示方式：7 = 最小化（不弹黑框）
SW_SHOW_MINIMIZED = 7

_CLSID_SHELL_LINK = "{00021401-0000-0000-C000-000000000046}"
_IID_ISHELL_LINK_W = "{000214F9-0000-0000-C000-000000000046}"
_IID_IPERSIST_FILE = "{0000010B-0000-0000-C000-000000000046}"

#: CoInitializeEx 的 apartment 模式
_COINIT_APARTMENTTHREADED = 2
_CLSCTX_INPROC_SERVER = 1

#: RPC_E_CHANGED_MODE —— 线程已被别人初始化成别的模式，仍然能用
_RPC_E_CHANGED_MODE = -2147417850  # 0x80010106

_ole32 = None

#: 每个线程一份的 COM 初始化状态（COM 的 apartment 是线程级的）。
class _ThreadState(threading.local):
    ready = False


_thread_state = _ThreadState()


def _ensure_ole32():
    global _ole32
    if _ole32 is None:
        try:
            _ole32 = ctypes.WinDLL("ole32")
        except (AttributeError, OSError) as exc:  # pragma: no cover - 非 Windows
            raise OSError(f"当前系统不支持 COM：{exc}") from exc
        _ole32.CoInitializeEx.argtypes = [c_void_p, c_int]
        _ole32.CoInitializeEx.restype = HRESULT
        _ole32.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_int, c_void_p,
                                           POINTER(POINTER(c_void_p))]
        _ole32.CoCreateInstance.restype = HRESULT
        _ole32.CoUninitialize.argtypes = []
    return _ole32


def _guid(text: str):
    import uuid

    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def _vfn(obj, index: int, restype, argtypes):
    """取 vtable 第 ``index`` 个方法并绑定到 ``obj``。"""
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    fn = ctypes.cast(table[index], ctypes.CFUNCTYPE(restype, c_void_p, *argtypes))
    return lambda *a, _fn=fn, _o=obj: _fn(_o, *a)


def _com_init() -> bool:
    """初始化 COM（**每个线程只做一次**，之后不再反复 CoInitialize/Uninitialize）。

    实测：每次 ``CoInitializeEx`` + ``CoUninitialize`` 一对要 20 ms，而
    初始化后一直保持只要 3 ms 一建 / 1 ms 一读 —— 而 COM 用的是每线程的
    apartment 状态，本来就该在整个线程生命周期里保持。
    """
    ole32 = _ensure_ole32()
    if getattr(_thread_state, "ready", False):
        return False
    hr = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
    code = hr & 0xFFFFFFFF
    if code == 0:
        _thread_state.ready = True          # S_OK
        return False
    if code == 1:
        _thread_state.ready = True          # S_FALSE：已初始化
        return False
    if code == _RPC_E_CHANGED_MODE & 0xFFFFFFFF:
        _thread_state.ready = True          # 已被别人初始化，照用不误
        return False
    raise OSError(f"CoInitializeEx 失败 hr=0x{code:08X}")


def _com_uninit(should: bool) -> None:
    if should:
        try:
            _ole32.CoUninitialize()
        except Exception:  # noqa: BLE001 - 释放失败不影响结果
            pass


def _new_shell_link():
    ole32 = _ensure_ole32()
    obj = POINTER(c_void_p)()
    hr = ole32.CoCreateInstance(byref(_guid(_CLSID_SHELL_LINK)), None,
                                _CLSCTX_INPROC_SERVER,
                                byref(_guid(_IID_ISHELL_LINK_W)), byref(obj))
    if hr != 0:
        raise OSError(f"创建 ShellLink 失败 hr=0x{hr & 0xFFFFFFFF:08X}")
    return obj


def _query_persist(obj):
    persist = POINTER(c_void_p)()
    _vfn(obj, 0, HRESULT, [c_void_p, POINTER(POINTER(c_void_p))])(
        byref(_guid(_IID_IPERSIST_FILE)), byref(persist))
    if not persist:
        raise OSError("取 IPersistFile 接口失败")
    return persist


def _get_string(obj, index: int) -> str:
    buf = ctypes.create_unicode_buffer(2048)
    hr = _vfn(obj, index, HRESULT, [c_wchar_p, c_int, POINTER(c_long),
                                    POINTER(c_int)])(buf, 2048, None, None)
    return buf.value if hr == 0 else ""


def write(path: str | os.PathLike, target: str, *, arguments: str = "",
          working_dir: str = "", description: str = "",
          window_style: int = SW_SHOW_MINIMIZED) -> None:
    """写一个 ``.lnk``。失败抛 ``OSError``。"""
    if os.name != "nt":  # pragma: no cover - 非 Windows
        raise OSError("当前系统不是 Windows，无法创建快捷方式。")
    init = _com_init()
    try:
        obj = _new_shell_link()
        _vfn(obj, 20, HRESULT, [c_wchar_p])(str(target))       # SetPath
        _vfn(obj, 11, HRESULT, [c_wchar_p])(str(arguments))     # SetArguments
        _vfn(obj, 9, HRESULT, [c_wchar_p])(str(working_dir))   # SetWorkingDirectory
        _vfn(obj, 7, HRESULT, [c_wchar_p])(str(description))   # SetDescription
        _vfn(obj, 15, HRESULT, [c_int])(int(window_style))     # SetShowCmd
        persist = _query_persist(obj)
        hr = _vfn(persist, 6, HRESULT, [c_wchar_p, c_int])(     # IPersistFile::Save
            os.path.abspath(str(path)), 1)
        if hr != 0:
            raise OSError(f"保存快捷方式失败 hr=0x{hr & 0xFFFFFFFF:08X}")
    finally:
        _com_uninit(init)


def read(path: str | os.PathLike) -> tuple[str, str, str]:
    """读一个 ``.lnk``，返回 ``(目标, 参数, 工作目录)``。失败抛 ``OSError``。"""
    if os.name != "nt":  # pragma: no cover - 非 Windows
        raise OSError("当前系统不是 Windows，无法读取快捷方式。")
    init = _com_init()
    try:
        obj = _new_shell_link()
        persist = _query_persist(obj)
        hr = _vfn(persist, 5, HRESULT, [c_wchar_p, c_int])(     # IPersistFile::Load
            os.path.abspath(str(path)), 0)
        if hr != 0:
            raise OSError(f"读取快捷方式失败 hr=0x{hr & 0xFFFFFFFF:08X}")
        return (_get_string(obj, 3),    # GetPath
                _get_string(obj, 10),   # GetArguments
                _get_string(obj, 8))    # GetWorkingDirectory
    finally:
        _com_uninit(init)


def available() -> bool:
    """本机能不能用 COM 建快捷方式。"""
    if os.name != "nt":
        return False
    try:
        init = _com_init()
    except OSError:
        return False
    try:
        _new_shell_link()
        return True
    except OSError:
        return False
    finally:
        _com_uninit(init)
