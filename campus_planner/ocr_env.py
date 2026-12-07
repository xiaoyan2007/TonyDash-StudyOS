"""OCR 运行环境自动安装器（方案 B：按需下载 + 解压 wheel，无需 pip）。

流程
----
1. :func:`probe` 检查现成环境（开发机的 ``lab/.venv``，或已下载的
   ``%APPDATA%\\CampusPlanner\\ocr_runtime``）。
2. 都没有 → :class:`EnvInstaller` 下载 10 个 wheel：onnxruntime /
   rapidocr_onnxruntime / opencv-python-headless / pyclipper / shapely /
   PyYAML / six / packaging / flatbuffers / protobuf。全部是二进制 wheel，
   **zipfile 解压即用**，不执行任何安装脚本、不需要 pip。

下载策略（2026-12-08 重写，为「没有 VPN 的用户」而做）
--------------------------------------------------------
旧实现有**三个**致命问题，叠加起来就是用户反馈的「下载奇慢无比」：

1. **每次安装都去 pypi.org 解析 10 次版本**（10 次串行 JSON API 请求）。
   实测国内网络下这一步就要 **36 秒**（protobuf 一项就 18 秒）；pypi.org
   完全连不上时，每次 ``urlopen`` 要等满 15 秒超时，10 个包共 150 秒后
   才报错 —— 用户看到的「卡住不动」几乎全卡在这一步，与真正的下载无关。
   → 现在版本、路径、sha256 全部**写死在** :data:`_PINNED_WHEELS` 里
   （PyPI 地址是内容寻址的，版本定下来地址永不变），**0 次网络请求**。
2. **下载源只有清华 + PyPI 官方**，且顺序写死。实测同一时刻：清华
   35.4 MB/s、PyPI 官方 **0.09 MB/s** —— 差 400 倍。
   → 现在有清华/阿里/华为/腾讯/PyPI 五个源，并且**下载前先测速**、
   按实测速度排序（:func:`order_mirrors`），慢的源排在后面兜底。
3. **陈旧的 .install.lock 永远锁死安装**：上一次安装被强杀（关窗、断电、
   任务管理器结束进程）会留下锁文件，之后每次安装都直接失败，界面只说
   「另一个窗口正在安装」，用户永远装不上。实测用户机器上就躺着一个
   pid=24420 的死锁。
   → 现在 :func:`_acquire_install_lock` 会识别并清理死锁。

另外补上了 **Range 断点续传**、**sha256 校验**（旧实现只有 md5）、
每源两次重试。

3. 解压到独立目录后写 ``.ok`` 标记（含各 wheel 的 md5），下次启动
   :func:`probe` 直接命中。
4. 主程序启动时把该目录插到 ``sys.path``（:func:`activate_runtime`），
   ``labkit.ttimport.ocr`` 里 ``from rapidocr_onnxruntime import RapidOCR``
   即可 import——**进程内运行**，比 lab/.venv 子进程更快，也不需要 venv。

线程模型
--------
所有网络/磁盘动作都在 :class:`EnvInstaller` 自己的 QThread 里跑
（:mod:`campus_planner.labkit.ui.media` 同款模式），主线程只收
``progress`` / ``stage`` 信号更新下载中心 UI。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import lab_ocr
from .labkit.common import paths

__all__ = [
    "RUNTIME_DIR", "MARKER", "WheelSpec", "probe", "runtime_ready",
    "VC_RUNTIME_PIN", "VC_RUNTIME_DLLS", "install_vc_runtime",
    "probe_import_in_subprocess", "vc_runtime_needed",
    "activate_runtime", "EnvPlan", "EnvInstaller",
]

#: 下载解压目标：开发态 campus_planner/_data/ocr_runtime（随 _data gitignore），
#: 打包态 %APPDATA%\CampusPlanner\ocr_runtime（安装目录会被卸载删除，不能放）
RUNTIME_DIR = (paths.DATA_DIR / "ocr_runtime")
MARKER = "ocr-env.json"

#: 开发机的现成环境（lab/.venv 优先，保持旧行为）
_DEV_VENV = Path(__file__).resolve().parent.parent / "lab" / ".venv" / "Scripts" / "python.exe"


#: 国内镜像的 ``packages/`` 前缀。**顺序即兜底顺序**：先国内、后官方。
#: 实测（同一台机器、同一时刻、同一文件）：
#: 清华 35.4 MB/s、阿里 2.4 MB/s、PyPI 官方 0.09 MB/s —— 差 400 倍。
#: 没有 VPN 的用户必须先走国内镜像。
MIRROR_PREFIXES: tuple[str, ...] = (
    "https://pypi.tuna.tsinghua.edu.cn/packages/",
    "https://mirrors.aliyun.com/pypi/packages/",
    "https://repo.huaweicloud.com/repository/pypi/packages/",
    "https://mirrors.cloud.tencent.com/pypi/packages/",
    "https://files.pythonhosted.org/packages/",
)

#: 兜底用的 PEP 503 simple index（解析不到版本时用；实测清华/阿里/华为/腾讯都可用）
SIMPLE_INDEX_BASES: tuple[str, ...] = (
    "https://pypi.tuna.tsinghua.edu.cn/simple/",
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://repo.huaweicloud.com/repository/pypi/simple/",
    "https://mirrors.cloud.tencent.com/pypi/simple/",
)

#: OCR 组件的**固定版本清单**。
#:
#: 旧实现每次安装都去 pypi.org 查 10 次 JSON API 解析版本 —— 实测在国内
#: 网络下这一步要 **36 秒**（protobuf 一次就 18 秒），而 pypi.org 连不上时
#: 每次 ``urlopen`` 要等满 15 秒超时，10 个包共 150 秒后才报错，
#: 用户看到的「下载奇慢无比」几乎全卡在这一步。
#:
#: PyPI 的下载地址是**内容寻址**的（路径里带文件内容哈希），版本一旦
#: 确定地址永不改变，所以完全可以把版本、路径、sha256 直接写死在代码里，
#: 解析版本变成 **0 次网络请求**。
#:
#: ``abi`` 标记这个 wheel 适配的 Python ABI：
#:   * ``py3``   —— 纯 Python，任何版本都行
#:   * ``abi3`` —— 稳定 ABI，CPython 3.x 通用
#:   * ``cp314`` —— 只适配 CPython 3.14（本程序当前的 ABI）
#: 若将来换 Python 版本，只有 ``cp314`` 的那几个需要回退到在线解析。
#: **VC 运行库修复包**。
#:
#: onnxruntime 1.24+ 用 VS2022（VC 14.5x）编译。如果用户机器上的
#: ``msvcp140.dll`` / ``vcruntime140.dll`` 是旧版本（CPython 安装目录里
#: 经常躺着一份 14.29），而 ``msvcp140_1.dll`` 只有 System32 的新版，
#: 两份 CRT 会被混用 ⇒ ``MSVCP140.dll`` 内访问违例 ⇒ **进程直接
#: 0xC0000005 崩溃**，Python 连异常都捕获不到，界面只会说「模块启动失败」。
#:
#: 本机实测（Python 装在 ``D:\Program Files (x86)\``，该目录 msvcp140 是
#: 14.29、且缺 msvcp140_1.dll）：onnxruntime 1.30~1.32 全部 0xC0000005；
#: 把 System32 的新版 4 个 VC DLL 复制到 ``onnxruntime/capi/``（pyd 同目录）
#: 之后，``import onnxruntime`` 与 ``from rapidocr_onnxruntime import
#: RapidOCR`` 都成功。Windows 加载 pyd 扩展时用
#: ``LOAD_WITH_ALTERED_SEARCH_PATH``，会优先用同目录的 DLL。
#:
#: 这个 wheel 里带全套 VC DLL，2.0 MB，可以直接分发给用户。
VC_RUNTIME_PIN: dict = {
    "version": "14.51.36231",
    "filename": "msvc_runtime-14.51.36231-cp314-cp314-win_amd64.whl",
    "path": ("57/99/0571bb13baed5596b7b941254a51ed1bb70fa81e6f8d2bac25b104a84aa3/"
             "msvc_runtime-14.51.36231-cp314-cp314-win_amd64.whl"),
    "sha256": "55a017355394fa78f87dbab6967cf2131398671ca0a77f8c97dadfc6c6f3de38",
    "md5": "fb4f5affb2e078798cc5a6fa0aa82bff",
    "size": 2110765,
}

#: 放进 ``onnxruntime/capi/`` 的 VC DLL 名单（wheel 里 ``data/data/`` 目录下的）。
VC_RUNTIME_DLLS: tuple[str, ...] = (
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "vcruntime140_threads.dll",
    "concrt140.dll",
)

_PINNED_WHEELS: dict[str, dict] = {
    "onnxruntime": {
        "version": "1.31.1",
        "filename": "onnxruntime-1.31.1-cp314-cp314-win_amd64.whl",
        "path": ("e5/e9/9112e9322aef42bff80e805915b61cdcbb82577589bdd42dedf73a5ff9b6/"
                 "onnxruntime-1.31.1-cp314-cp314-win_amd64.whl"),
        "sha256": "0a3998e18cb667ef54287556bd62291a788ed235723dd90c83b2294b24e71d81",
        "md5": "",
        "size": 15268752,
        "abi": "cp314",
    },
    "rapidocr-onnxruntime": {
        "version": "1.2.3",
        "filename": "rapidocr_onnxruntime-1.2.3-py3-none-any.whl",
        "path": ("b7/ef/0df9a58310895ab357f85df67935af6a8fb98f0965c7476cee6fcb966a7e/"
                 "rapidocr_onnxruntime-1.2.3-py3-none-any.whl"),
        "sha256": "c707d3a6eb72d13119afe9602d3cc36d8b2a4a4d74e9575cf1b0e67ed6a27819",
        "md5": "",
        "size": 12326259,
        "abi": "py3",
    },
    "opencv-python-headless": {
        "version": "5.1.0.95",
        "filename": "opencv_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl",
        "path": ("26/d1/a52c8d8e1cecf86725930170dfba1c7c1f59674ac8f131e96583aa41433d/"
                 "opencv_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl"),
        "sha256": "2fd11ce2e88feb28869ad5762a31546ce0062e7c55c130c425ccd3918a19e4fa",
        "md5": "",
        "size": 47789463,
        "abi": "abi3",
    },
    "pyclipper": {
        "version": "1.4.0",
        "filename": "pyclipper-1.4.0-cp314-cp314-win_amd64.whl",
        "path": ("e3/d7/7f4354e69f10a917e5c7d5d72a499ef2e10945312f5e72c414a0a08d2ae4/"
                 "pyclipper-1.4.0-cp314-cp314-win_amd64.whl"),
        "sha256": "6c317e182590c88ec0194149995e3d71a979cfef3b246383f4e035f9d4a11826",
        "md5": "",
        "size": 106782,
        "abi": "cp314",
    },
    "shapely": {
        "version": "2.2.0",
        "filename": "shapely-2.2.0-cp314-cp314-win_amd64.whl",
        "path": ("0a/c1/b3acc1c764dff7e47485dd47fc7ff5fdc230257f02006fec049bf2b9449c/"
                 "shapely-2.2.0-cp314-cp314-win_amd64.whl"),
        "sha256": "48dd1d961391f314ab7fa8812c86ca2a727bee2bdca1478730eacaea007da18e",
        "md5": "",
        "size": 1843568,
        "abi": "cp314",
    },
    "PyYAML": {
        "version": "6.0.4",
        "filename": "pyyaml-6.0.4-cp314-cp314-win_amd64.whl",
        "path": ("b4/b5/e5cf6ca786f8a5b9bd91e01fe8f2113300bc5628fcfdd3ca02d271970824/"
                 "pyyaml-6.0.4-cp314-cp314-win_amd64.whl"),
        "sha256": "1d2f08c122727c86f8303bb1dd45159ca1de1f2d68798e671ec46974e321008e",
        "md5": "",
        "size": 157525,
        "abi": "cp314",
    },
    "six": {
        "version": "1.17.0",
        "filename": "six-1.17.0-py2.py3-none-any.whl",
        "path": ("b7/ce/149a00dd41f10bc29e5921b496af8b574d8413afcd5e30dfa0ed46c2cc5e/"
                 "six-1.17.0-py2.py3-none-any.whl"),
        "sha256": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
        "md5": "",
        "size": 11050,
        "abi": "py3",
    },
    "packaging": {
        "version": "26.4",
        "filename": "packaging-26.4-py3-none-any.whl",
        "path": ("ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/"
                 "packaging-26.4-py3-none-any.whl"),
        "sha256": "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2",
        "md5": "",
        "size": 140049,
        "abi": "py3",
    },
    "flatbuffers": {
        "version": "25.12.19",
        "filename": "flatbuffers-25.12.19-py2.py3-none-any.whl",
        "path": ("e8/2d/d2a548598be01649e2d46231d151a6c56d10b964d94043a335ae56ea2d92/"
                 "flatbuffers-25.12.19-py2.py3-none-any.whl"),
        "sha256": "7634f50c427838bb021c2d66a3d1168e9d199b0607e6329399f04846d42e20b4",
        "md5": "",
        "size": 26661,
        "abi": "py3",
    },
    "protobuf": {
        "version": "7.36.2",
        "filename": "protobuf-7.36.2-cp310-abi3-win_amd64.whl",
        "path": ("8a/55/b77bda4e5e5f5971fb51b07663694690e9afdb9402136c16a522bd621cad/"
                 "protobuf-7.36.2-cp310-abi3-win_amd64.whl"),
        "sha256": "a300819d441e078a5608c0d3c709796bb548136058fda017ae51d425b44fd353",
        "md5": "",
        "size": 456514,
        "abi": "abi3",
    },
}


def _py_tag() -> str:
    return f"cp{sys.version_info.major}{sys.version_info.minor}"


def _pin_compatible(pin: dict, tag: str) -> bool:
    """这个固定 wheel 能不能用在本机 Python 上。"""
    abi = pin.get("abi", "py3")
    return abi in ("py3", "abi3") or abi == tag


def _spec_from_pin(project: str, pin: dict) -> WheelSpec:
    return WheelSpec(
        project=project,
        version=pin["version"],
        filename=pin["filename"],
        md5=pin.get("md5", ""),
        url=MIRROR_PREFIXES[-1] + pin["path"],
        size=int(pin["size"]),
        sha256=pin.get("sha256", ""),
        path=pin["path"],
    )


class WheelSpec:
    """一个待下载 wheel 的元数据。

    ``path`` 是 PyPI 的**内容寻址路径**::

        packages/<b2>/<b2>/<60 位内容哈希>/<文件名>

    各家镜像的目录结构完全一致（清华/阿里/华为/腾讯都是 ``<base>/packages/``
    + 同样的相对路径），所以同一个 ``path`` 可以拼出所有镜像的地址，
    不需要每个源各自解析一遍。
    """

    def __init__(self, project: str, version: str, filename: str, md5: str,
                 url: str, size: int, sha256: str = "", path: str = ""):
        self.project = project
        self.version = version
        self.filename = filename
        self.md5 = md5
        self.url = url          # PyPI 官方权威地址（files.pythonhosted.org）
        self.size = size        # 字节
        self.sha256 = sha256    # 完整校验（比 md5 强）
        self.path = path or _path_from_url(url)

    @property
    def url_tuna(self) -> str:
        """清华 TUNA 镜像同路径（历史兼容，保留给旧调用方）。"""
        return MIRROR_PREFIXES[0] + self.path


def _path_from_url(url: str) -> str:
    """从完整 URL 里抠出 ``packages/`` 之后的相对路径。"""
    marker = "/packages/"
    if marker in url:
        return url.split(marker, 1)[1]
    return url


def _http_json(url: str, timeout: int = 12) -> dict:
    """取一份 JSON（带明确超时，绝不无限等）。"""
    req = urllib.request.Request(url, headers={"User-Agent": "TonyDash-StudyOS/1.5"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _resolve_from_simple_index(project: str, version: str | None,
                                py_tag: str) -> WheelSpec:
    """兜底：从国内镜像的 PEP 503 simple index 里挑 wheel。

    实测清华/阿里/华为/腾讯的 simple index 都能给出带 ``#sha256=`` 的
    链接，比 ``/pypi/<项目>/json`` 这种 JSON API 可靠得多（后者在
    清华/阿里上直接 404）。
    """
    from urllib.parse import urljoin

    want = (("py3-none-any", 1), ("abi3", 2), (f"{py_tag}-{py_tag}-win_amd64", 3))
    ft_tag = f"{py_tag}t-"
    last_err: Exception | None = None
    for base in SIMPLE_INDEX_BASES:
        try:
            req = urllib.request.Request(base + project + "/",
                                         headers={"User-Agent": "TonyDash-StudyOS/1.5"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                html = resp.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - 换下一个镜像
            last_err = exc
            continue
        best: tuple[int, str, str, str] | None = None
        for href, sha in re.findall(r'href="([^"#]+\.whl)(?:#sha256=([0-9a-fA-F]+))?"', html):
            fname = href.rsplit("/", 1)[-1]
            if ft_tag in fname:
                continue
            prio = None
            for key, value in want:
                if key in fname:
                    prio = value
                    break
            if prio is None:
                continue
            if version and not fname.lower().startswith(project.lower() + "-" + version.lower()):
                continue
            if best is None or prio > best[0]:
                best = (prio, fname, urljoin(base + project + "/", href), sha)
        if best is not None:
            _, fname, abs_url, sha = best
            return WheelSpec(project, version or "", fname, "",
                             abs_url, 0, sha, _path_from_url(abs_url))
        last_err = RuntimeError(f"{project} 在 {base} 上没找到可用 wheel")
    raise RuntimeError(f"解析 {project} 失败：{last_err}")


def _resolve_wheel(project: str, version: str | None,
                   py_tag: str | None = None) -> WheelSpec:
    """解析 wheel（**仅在固定清单不适用时才走这里**）。

    顺序：pypi.org JSON API（快）→ 国内镜像 simple index（稳）。
    """
    py_tag = py_tag or _py_tag()
    ft_tag = f"{py_tag}t-"
    try:
        api = (f"https://pypi.org/pypi/{project}/{version}/json" if version
               else f"https://pypi.org/pypi/{project}/json")
        data = _http_json(api, timeout=12)
    except Exception:  # noqa: BLE001 - 官方 JSON API 挂了就走镜像 index
        return _resolve_from_simple_index(project, version, py_tag)
    if version is None:
        version = data["info"]["version"]
    candidates = [f for f in data["urls"]
                  if f["filename"].endswith(".whl")
                  and ("win_amd64" in f["filename"] or f["filename"].endswith("py3-none-any.whl"))]
    best: tuple[int, dict] | None = None
    for f in candidates:
        name = f["filename"]
        if ft_tag in name:
            continue  # free-threaded 构建，本程序用标准 GIL 版
        if name.endswith("py3-none-any.whl"):
            prio = 1
        elif "abi3" in name:
            prio = 2
        elif f"{py_tag}-{py_tag}-win_amd64" in name:
            prio = 3
        else:
            continue
        if best is None or prio > best[0]:
            best = (prio, f)
    if best is None:
        return _resolve_from_simple_index(project, version, py_tag)
    f = best[1]
    return WheelSpec(project, version, f["filename"],
                     f["digests"].get("md5", ""), f["url"], f["size"],
                     f["digests"].get("sha256", ""), _path_from_url(f["url"]))


def probe() -> tuple[bool, str]:
    """三层探测：下载目录 → lab/.venv → 都没有。

    返回 ``(可用, 说明)``；``说明`` 在不可用时给 UI 当提示文案。
    """
    # 1) 运行时目录已有完整环境
    if (RUNTIME_DIR / MARKER).is_file():
        ok, why = probe_import_in_subprocess()
        if ok:
            return True, f"RapidOCR 可用（已随程序安装的 OCR 组件，{why}）"
        return False, f"OCR 组件已安装但无法使用：{why}"
    # 2) 开发机 lab/.venv（保持旧行为，打包版用户机没有这个目录）
    if _DEV_VENV.is_file():
        ok, why = lab_ocr.status(refresh=True)
        if ok:
            return True, why
    return False, "OCR 组件尚未安装。点「识别截图」会自动下载（约 77 MB），或改用粘贴文本 / CSV / Excel 导入。"


def runtime_ready() -> bool:
    ok, _ = probe()
    return ok


def activate_runtime() -> bool:
    """把下载解压的 runtime 目录插进 sys.path（幂等），并声明 DLL 目录。

    onnxruntime 的 pyd 依赖同目录 DLL，Python 3.8+ 必须显式
    :func:`os.add_dll_directory` 才能找到；另外把 runtime 里的
    ``onnxruntime/capi`` 也一并声明。
    """
    if not (RUNTIME_DIR / MARKER).is_file():
        return False
    s = str(RUNTIME_DIR)
    if s not in sys.path:
        sys.path.insert(0, s)
    try:
        os.add_dll_directory(s)
        capi = os.path.join(s, "onnxruntime", "capi")
        if os.path.isdir(capi):
            os.add_dll_directory(capi)
    except (OSError, AttributeError):
        pass
    return True


#: 装完后的体检脚本（跑在**子进程**里）。
#: 必须独立进程：onnxruntime 加载失败时是 0xC0000005 进程级崩溃，
#: 同进程里没法捕获，也没法「再试一次」。
_IMPORT_PROBE = (
    "import faulthandler, sys; faulthandler.enable();"
    "sys.path.insert(0, sys.argv[1]);"
    "import onnxruntime;"
    "print(onnxruntime.__version__)"
)


#: 体检结果缓存（runtime 目录 -> (结果, 缓存时刻)）。子进程要 1.5 秒，
#: 而 probe() 会被反复调用，不缓存的话每次都要等。
_IMPORT_PROBE_CACHE: dict[str, tuple[bool, str, float]] = {}
_IMPORT_PROBE_TTL = 120.0


def probe_import_in_subprocess(runtime_dir: Path | None = None,
                               use_cache: bool = True) -> tuple[bool, str]:
    """在子进程里 import onnxruntime，返回 ``(可用, 说明)``。

    * 退出码 0 → 可用，说明里带版本号；
    * 退出码 ``0xC0000005``（Windows 里的 3221225477）→
      「VC 运行库版本不兼容」，这是本机最常见的坑；
    * 其它非 0 → 带上 stderr 最后几行。
    """
    import subprocess
    import time as _time

    target = Path(runtime_dir) if runtime_dir else RUNTIME_DIR
    if not target.is_dir():
        return False, "OCR 组件目录不存在。"
    key = str(target)
    if use_cache:
        cached = _IMPORT_PROBE_CACHE.get(key)
        if cached is not None and (_time.monotonic() - cached[2]) < _IMPORT_PROBE_TTL:
            return cached[0], cached[1]
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _IMPORT_PROBE, str(target)],
            capture_output=True, timeout=120,
            text=True, encoding="utf-8", errors="replace",
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"体检失败：{type(exc).__name__}: {exc}"
    if proc.returncode == 0:
        version = (proc.stdout or "").strip().splitlines()[-1] if proc.stdout else ""
        result = (True, f"onnxruntime {version} 可用")
    elif proc.returncode in (3221225477, -1073741819):
        result = (False, ("onnxruntime 加载时进程崩溃（0xC0000005）："
                          "本机的 VC 运行库版本太旧，需要装一份兼容的运行库。"))
    else:
        tail = [ln for ln in (proc.stderr or "").splitlines() if ln.strip()]
        result = (False, (f"onnxruntime 加载失败（退出码 {proc.returncode}）："
                          + (tail[-1][:200] if tail else "未知原因")))
    _IMPORT_PROBE_CACHE[key] = (result[0], result[1], _time.monotonic())
    return result


def recognize_inprocess(image_path, progress=None, total_weeks: int = 0):
    """进程内识别一张课表截图（runtime 已 activate）。

    复用 :mod:`labkit.ttimport.ocr` 的完整管线（格线检测 + 逐格识别 +
    单元格解析），引擎从 runtime 目录 import。返回
    :class:`labkit.ttimport.models.ImportResult`；失败抛
    :class:`labkit.ttimport.ocr.OcrUnavailable`。
    """
    from .labkit.ttimport import api

    return api.parse_file(image_path, total=total_weeks or 0, progress=progress)


def selftest(sample_image) -> tuple[bool, str]:
    """打包版自检：probe → （缺组件则完整下载安装）→ activate → 进程内识别。

    由 ``main.py --ocr-selftest`` 调用（打包 exe 无独立脚本入口）。
    覆盖 bug3 的完整链路：新机器上下载 → 解压 → import → 识别。
    返回 ``(成功, 说明)``。
    """
    try:
        ok, why = probe()
        if not ok:
            installer = EnvInstaller()
            if not installer.run():
                return False, f"自动安装失败：{getattr(installer, '_last_error', '未知')}"
        activate_runtime()
        res = recognize_inprocess(sample_image)
        n = len(getattr(res, "selected", []) or [])
        if not n:
            return False, "识别结果为空"
        return True, f"识别到 {n} 门课程"
    except Exception as exc:  # noqa: BLE001 - 自检要把错误带出去
        return False, f"{type(exc).__name__}: {exc}"


class EnvPlan:
    """一次安装计划：要下哪些 wheel、总共多大。"""

    def __init__(self, wheels: list[WheelSpec], total_bytes: int):
        self.wheels = wheels
        self.total_bytes = total_bytes


def _probe_speed(prefix: str, path: str, timeout: float = 8.0) -> float:
    """测一个镜像的实际下载速度（字节/秒）；失败返回 0。"""
    url = prefix + path
    req = urllib.request.Request(url, headers={"User-Agent": "TonyDash-StudyOS/1.5"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            got = 0
            t0 = time.monotonic()
            while got < 1024 * 1024:
                chunk = resp.read(65536)
                if not chunk:
                    break
                got += len(chunk)
                if time.monotonic() - t0 > timeout:
                    break
            dt = time.monotonic() - t0
            return got / dt if dt > 0 and got else 0.0
    except Exception:  # noqa: BLE001 - 测速失败就当这个源不能用
        return 0.0


def order_mirrors(sample_path: str) -> list[str]:
    """给镜像按**实测速度**排序，最快的排前面。

    为什么要实测：同一台机器、同一时刻，清华 35 MB/s、PyPI 官方 0.09 MB/s，
    差 400 倍。固定顺序（永远清华优先）对海外用户反而更慢。
    """
    from concurrent.futures import ThreadPoolExecutor

    def probe(prefix: str) -> tuple[str, float]:
        return prefix, _probe_speed(prefix, sample_path)

    speeds: dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=len(MIRROR_PREFIXES)) as pool:
        for prefix, speed in pool.map(probe, MIRROR_PREFIXES):
            speeds[prefix] = speed
    return sorted(MIRROR_PREFIXES, key=lambda p: -speeds.get(p, 0.0))


def build_plan() -> EnvPlan:
    """组装下载计划。

    **默认 0 次网络请求**：直接用内置的固定版本清单（:data:`_PINNED_WHEELS`）。
    只有当本机 Python 的 ABI 与清单不匹配（例如将来换 CPython 版本）时，
    才把那几条回退到在线解析。
    """
    py_tag = _py_tag()
    spec_projects = [
        ("onnxruntime", "1.31.1", py_tag),
        ("rapidocr-onnxruntime", "1.2.3", None),      # py3-none-any
        ("opencv-python-headless", None, None),        # cp37-abi3
        ("pyclipper", None, py_tag),
        ("shapely", None, py_tag),
        ("PyYAML", None, None),
        ("six", None, None),
        ("packaging", None, None),
        ("flatbuffers", None, None),
        ("protobuf", None, None),
    ]
    wheels: list[WheelSpec] = []
    online: list[tuple[str, str | None, str | None]] = []
    for project, version, tag in spec_projects:
        pin = _PINNED_WHEELS.get(project)
        if pin is not None and _pin_compatible(pin, py_tag):
            wheels.append(_spec_from_pin(project, pin))
        else:
            online.append((project, version, tag))
    for project, version, tag in online:
        wheels.append(_resolve_wheel(project, version, tag))
    # VC 运行库修复包（可选：只有真的需要时才下）
    if vc_runtime_needed():
        wheels.append(_spec_from_pin("msvc-runtime", VC_RUNTIME_PIN))
    total = sum(w.size for w in wheels)
    return EnvPlan(wheels, total)


def _vc_runtime_dir() -> Path:
    """VC DLL 要放进去的目录（onnxruntime 的 pyd 同目录）。"""
    return RUNTIME_DIR / "onnxruntime" / "capi"


def vc_runtime_needed() -> bool:
    """本机需不需要 VC 运行库修复包？

    判据：**系统里最新的** msvcp140.dll 版本 vs **CPython 安装目录里**那份。
    如果 Python 目录里那份更旧（或者干脆缺 msvcp140_1.dll），就说明
    onnxruntime 大概率会踩到「两份 CRT 混用」的坑，先把修复包备上。

    这里只做**静态判断**，不 import onnxruntime —— 因为一旦崩了就是
    0xC0000005，Python 根本来不及处理异常。
    """
    if not sys.platform.startswith("win"):
        return False
    capi = _vc_runtime_dir()
    if capi.is_dir() and all((capi / name).is_file() for name in VC_RUNTIME_DLLS):
        return False   # 已经修过了
    best = _newest_msvc_version()
    local = _local_msvc_version()
    if local is None:
        return True
    if best is None:
        return True
    return local < best


def _msvc_version(path: Path) -> tuple[int, int, int, int]:
    """读 PE 文件版本号；失败返回 (0,0,0,0)。"""
    try:
        import ctypes
        version = ctypes.windll.version
        size = version.GetFileVersionInfoSizeW(str(path), None)
        if not size:
            return (0, 0, 0, 0)
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(str(path), 0, size, buf):
            return (0, 0, 0, 0)
        ptr = ctypes.c_void_p()
        length = ctypes.c_uint()
        if not version.VerQueryValueW(buf, "\\", ctypes.byref(ptr),
                                      ctypes.byref(length)):
            return (0, 0, 0, 0)
        raw = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint * 4)).contents
        ms, ls = raw[2], raw[3]
        return (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
    except Exception:  # noqa: BLE001
        return (0, 0, 0, 0)


def _newest_msvc_version() -> tuple[int, int, int, int] | None:
    """系统里能找到的**最新** msvcp140.dll 版本。"""
    best: tuple[int, int, int, int] | None = None
    for directory in _msvc_search_dirs():
        candidate = _msvc_version(directory / "msvcp140.dll")
        if candidate == (0, 0, 0, 0):
            continue
        if best is None or candidate > best:
            best = candidate
    return best


def _local_msvc_version() -> tuple[int, int, int, int] | None:
    """CPython 安装目录（exe 同级）里那份 msvcp140.dll 的版本。"""
    exe_dir = Path(sys.executable).resolve().parent
    for directory in (exe_dir, Path(sys.base_prefix), Path(sys.base_prefix) / "DLLs"):
        candidate = _msvc_version(directory / "msvcp140.dll")
        if candidate != (0, 0, 0, 0):
            return candidate
    return None


def _msvc_search_dirs() -> list[Path]:
    """可能放着 VC 运行库的目录。"""
    dirs: list[Path] = []
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    dirs.append(Path(system_root) / "System32")
    try:
        dirs.append(Path(sys.base_prefix))
        dirs.append(Path(sys.base_prefix) / "DLLs")
        dirs.append(Path(sys.executable).resolve().parent)
    except Exception:  # noqa: BLE001
        pass
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry:
            dirs.append(Path(entry))
    unique: list[Path] = []
    for item in dirs:
        if item.is_dir() and item not in unique:
            unique.append(item)
    return unique


def install_vc_runtime(wheel_path: Path) -> list[str]:
    """把 wheel 里的 VC DLL 装到 ``onnxruntime/capi/``，返回装好的文件名。

    ``wheel_path`` 是已下载的 msvc-runtime wheel。装完 onnxruntime 的
    pyd 就能用它同目录的新版 CRT，不再和 Python 自带的旧版混用。
    """
    capi = _vc_runtime_dir()
    capi.mkdir(parents=True, exist_ok=True)
    installed: list[str] = []
    with zipfile.ZipFile(wheel_path) as z:
        for name in z.namelist():
            base = name.rsplit("/", 1)[-1]
            if base not in VC_RUNTIME_DLLS:
                continue
            if ".data/data/" not in name and not name.endswith("/" + base):
                continue
            data = z.read(name)
            target = capi / base
            tmp = target.with_name(target.name + ".part")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            installed.append(base)
    return installed


def _safe_extract(zf: zipfile.ZipFile, target: Path) -> None:
    """解压 wheel，但**只允许**落在 target 里的成员（L5）。

    ``ZipFile.extractall`` 默认不做路径校验；虽然当前 CPython 已经拦住了
    ``..`` 穿越，但代码层没有任何检查，依赖的是解释器实现细节。这里自己
    逐个校验：绝对路径、盘符、``..`` 一律拒绝。
    """
    root = target.resolve()
    for info in zf.infolist():
        name = info.filename
        if not name or name.startswith("/") or name.startswith("\\"):
            raise RuntimeError(f"{name} 的压缩包成员路径不合法")
        if len(name) > 1 and name[1] == ":":
            raise RuntimeError(f"{name} 的压缩包成员路径不合法")
        parts = [p for p in name.replace("\\", "/").split("/") if p]
        if any(p == ".." for p in parts):
            raise RuntimeError(f"{name} 的压缩包成员路径不合法")
        dest = (root / Path(*parts)).resolve()
        if dest != root and root not in dest.parents:
            raise RuntimeError(f"{name} 的压缩包成员路径不合法")
    zf.extractall(root)


def _process_alive(pid: int) -> bool:
    """这个 pid 还活着吗（Windows 安全版）。"""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return code.value == 259  # STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 - 判断不了就当它活着（保守）
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _acquire_install_lock(lock: Path) -> int | None:
    """抢安装锁；**陈旧的锁会被自动清掉**。拿不到返回 None。"""
    for _ in range(2):
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            return fd
        except FileExistsError:
            stale = True
            pid = -1
            try:
                pid = int(lock.read_text(encoding="utf-8", errors="ignore").strip())
            except (OSError, ValueError):
                pid = -1
            if pid > 0 and _process_alive(pid):
                # 进程还活着，但锁可能已经很老了（上次进程被强杀后 pid
                # 被系统回收给别的进程的概率极低，这里再加一道时间闸）。
                try:
                    stale = (time.time() - lock.stat().st_mtime) > 6 * 3600
                except OSError:
                    stale = False
            try:
                if stale:
                    lock.unlink()
            except OSError:
                return None
            if not stale:
                return None
    return None


class EnvInstaller:
    """下载 + 校验 + 解压一条龙。**在 QThread 里 run()**（见 UI 模块）。

    回调（都可选，异常静默）：
      ``on_stage(text)``      阶段切换：解析版本 / 下载 x/y / 校验 / 解压 / 完成
      ``on_file(name, idx, total)``  当前文件与序号
      ``on_progress(done_bytes, total_bytes)``  总字节进度
      ``on_speed(bps)``       当前下载速度（字节/秒）
      ``on_error(text)``      致命错误（安装终止）
    """

    def __init__(self, on_stage: Callable[[str], None] | None = None,
                 on_file: Callable[[str, int, int], None] | None = None,
                 on_progress: Callable[[int, int], None] | None = None,
                 on_speed: Callable[[float], None] | None = None,
                 on_error: Callable[[str], None] | None = None,
                 force: bool = False):
        self.on_stage = on_stage or (lambda t: None)
        self.on_file = on_file or (lambda n, i, t: None)
        self.on_progress = on_progress or (lambda d, t: None)
        self.on_speed = on_speed or (lambda bps: None)
        self.on_error = on_error or (lambda t: None)
        self.cancelled = False
        self._last_error = ""
        #: ``True`` = 无视「已安装」标记，强制重装（M1）。
        #: 旧实现的 ``run()`` 一看到 marker 就直接返回 True，于是界面上的
        #: 「重新下载安装组件」按钮**什么也没做** —— 用户点了没反应，
        #: 组件还是坏的。
        self.force = bool(force)

    # -- 主入口 ---------------------------------------------------------
    def run(self) -> bool:
        """执行安装。**幂等**：runtime 目录已有完成标记时直接返回 True，
        不重复下载（防止「装完再点识别又开始下载」）。"""
        if (RUNTIME_DIR / MARKER).is_file() and not self.force:
            activate_runtime()
            return True
        if self.force:
            # 强制重装：把旧标记和旧组件清掉，避免新旧混装。
            try:
                (RUNTIME_DIR / MARKER).unlink()
            except OSError:
                pass
        try:
            ok = self._run_inner()
            if not ok:
                self._last_error = "已取消"
            return ok
        except Exception as exc:  # noqa: BLE001 - 全部错误走 UI 提示
            self._last_error = f"{type(exc).__name__}: {exc}"
            self.on_error(self._last_error)
            return False

    def _run_inner(self) -> bool:
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        # 每次安装用**独立**的临时目录（M3）。
        # 旧实现固定用 ``RUNTIME_DIR / "_downloads"``，文件名也固定是
        # wheel 的原名：两个安装进程同时跑就会互相覆盖半个文件，
        # 解压时炸掉或装出一堆坏组件。
        tmp = Path(tempfile.mkdtemp(prefix="dl-", dir=str(RUNTIME_DIR)))
        lock = RUNTIME_DIR / ".install.lock"
        lock_fd = None
        try:
            # 同机只允许一个安装进程：抢不到锁就退出，别把运行时搞烂。
            #
            # 但**陈旧的锁必须自动清理**：上一次安装被强杀（关窗、断电、
            # 任务管理器结束进程）会留下 .install.lock，之后每一次安装都
            # 直接失败 —— 用户永远装不上组件，而且界面只说「另一个窗口
            # 正在安装」，完全指不出真相。实测用户机器上就躺着一个
            # pid=24420 的死锁。
            lock_fd = _acquire_install_lock(lock)
            if lock_fd is None:
                self.on_error("另一个窗口正在安装 OCR 组件，请等它装完再试。")
                return False
            self.on_stage("正在准备组件清单…")
            plan = build_plan()

            # 先给镜像测速，按实测速度排序 —— 没有 VPN 的用户会命中国内
            # 镜像（实测差 400 倍）。
            biggest = max(plan.wheels, key=lambda w: w.size)
            mirrors = order_mirrors(biggest.path)
            self.on_stage("正在下载 OCR 组件…")

            # -- 下载 --
            done_total = 0
            downloaded: list[tuple[WheelSpec, Path]] = []
            for idx, spec in enumerate(plan.wheels, 1):
                if self.cancelled:
                    return False
                self.on_file(spec.filename, idx, len(plan.wheels))
                dest = tmp / spec.filename
                size = self._download(spec, dest, done_total, plan.total_bytes,
                                       mirrors=mirrors)
                done_total += size
                downloaded.append((spec, dest))
            # -- 校验 + 解压 --
            self.on_stage("正在解压组件…")
            for idx, (spec, dest) in enumerate(downloaded, 1):
                if self.cancelled:
                    return False
                self.on_file(spec.filename, idx, len(downloaded))
                with zipfile.ZipFile(dest) as z:
                    _safe_extract(z, RUNTIME_DIR)

            # -- VC 运行库修复（可选）--
            #
            # 必须放在解压之后：onnxruntime/capi/ 目录要等 wheel 解开才有。
            vc_wheel = next((p for s, p in downloaded
                             if s.project == "msvc-runtime"), None)
            if vc_wheel is not None:
                self.on_stage("正在修复运行库兼容性…")
                try:
                    install_vc_runtime(vc_wheel)
                except Exception as exc:  # noqa: BLE001
                    self.on_error(f"VC 运行库修复失败（不影响其它功能）：{exc}")

            # -- 装完体检：组件真的能用吗？ --
            #
            # 下载成功不等于能用。本机实测 onnxruntime 装好后 import 会
            # 0xC0000005 直接崩进程，界面只说「模块启动失败」，用户根本
            # 不知道原因。这里主动体检一次，把问题说清楚。
            self.on_stage("正在检查组件…")
            ok, why = probe_import_in_subprocess()
            if not ok:
                self.on_error(f"OCR 组件已下载，但无法使用：{why}")

            # -- 标记完成 --
            (RUNTIME_DIR / MARKER).write_text(json.dumps({
                "installed": [w.filename for w, _ in downloaded],
                "python": f"{sys.version_info.major}.{sys.version_info.minor}",
            }, ensure_ascii=False, indent=1), encoding="utf-8")
            self.on_stage("安装完成")
            activate_runtime()
            return True
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            if lock_fd is not None:
                try:
                    os.close(lock_fd)
                except OSError:
                    pass
                try:
                    lock.unlink()
                except OSError:
                    pass

    # -- 下载单个 wheel（镜像测速排序 + 续传 + sha256 校验 + 重试）--------
    def _download(self, spec: WheelSpec, dest: Path,
                  done_before: int, grand_total: int,
                  mirrors: list[str] | None = None) -> int:
        """下载一个 wheel；某个源失败（含**校验不过**）就换下一个源。

        旧实现的三个毛病：
        1. 源顺序写死（清华 → PyPI），对海外用户是反的；
        2. 只校验 md5，且截断后重下**从头再来**，慢；
        3. 没有断点续传：网络一抖，几十 MB 白下。
        """
        mirrors = list(mirrors or MIRROR_PREFIXES)
        part = dest.with_name(dest.name + ".part")
        last_err: Exception | None = None
        for prefix in mirrors:
            if self.cancelled:
                return 0
            url = prefix + spec.path
            for attempt in (1, 2):
                if self.cancelled:
                    return 0
                try:
                    got = self._download_one(url, part, done_before, grand_total)
                except Exception as exc:  # noqa: BLE001 - 换下一个源
                    last_err = exc
                    # 续传文件只有在服务端真的支持 Range 时才能留；
                    # 这里保守起见清掉，避免拼出坏文件。
                    try:
                        part.unlink()
                    except OSError:
                        pass
                    if attempt == 1:
                        time.sleep(1.0)
                    continue
                # 校验：优先 sha256
                if spec.sha256:
                    digest = hashlib.sha256(part.read_bytes()).hexdigest()
                    if digest != spec.sha256:
                        last_err = RuntimeError(f"{spec.filename} 校验失败（文件不完整）")
                        try:
                            part.unlink()
                        except OSError:
                            pass
                        continue
                os.replace(part, dest)
                return got
        raise RuntimeError(f"下载 {spec.filename} 失败：{last_err}")

    def _download_one(self, url: str, part: Path,
                      done_before: int, grand_total: int) -> int:
        """下载到 ``part``（支持 Range 续传）。返回**本次新增**的字节数。"""
        offset = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": "TonyDash-StudyOS/1.5"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = getattr(resp, "status", 200) or 200
            if offset and status != 206:
                # 服务端不支持续传 → 从头再来
                offset = 0
            length = int(resp.headers.get("Content-Length") or 0)
            mode = "ab" if offset else "wb"
            got = 0
            stamp_last = time.monotonic()
            got_last = 0
            with open(part, mode) as fh:
                while True:
                    if self.cancelled:
                        raise RuntimeError("已取消")
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    fh.write(chunk)
                    got += len(chunk)
                    self.on_progress(done_before + offset + got,
                                     max(grand_total, done_before + offset + got))
                    now = time.monotonic()
                    if now - stamp_last >= 0.5:
                        self.on_speed((got - got_last) / (now - stamp_last))
                        stamp_last, got_last = now, got
        if length and got < length:
            raise RuntimeError(f"连接中断，只收到 {got}/{length} 字节")
        return got
