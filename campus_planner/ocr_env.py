"""OCR 运行环境自动安装器（方案 B：按需下载 + 解压 wheel，无需 pip）。

流程
----
1. :func:`probe` 检查现成环境（开发机的 ``lab/.venv``，或已下载的
   ``%APPDATA%\\CampusPlanner\\ocr_runtime``）。
2. 都没有 → :class:`EnvInstaller` 从 PyPI（或清华 TUNA 镜像，自动回退）
   下载 5 个 wheel：onnxruntime / rapidocr_onnxruntime /
   opencv-python-headless / pyclipper / shapely（pyyaml、six 等纯 py 小件
   直接从 rapidocr wheel 里带出的依赖表补齐）。全部是二进制 wheel，
   **zipfile 解压即用**，不执行任何安装脚本、不需要 pip。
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
import shutil
import socket
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import lab_ocr
from .labkit.common import paths

__all__ = [
    "RUNTIME_DIR", "MARKER", "WheelSpec", "probe", "runtime_ready",
    "activate_runtime", "EnvPlan", "EnvInstaller",
]

#: 下载解压目标：开发态 campus_planner/_data/ocr_runtime（随 _data gitignore），
#: 打包态 %APPDATA%\CampusPlanner\ocr_runtime（安装目录会被卸载删除，不能放）
RUNTIME_DIR = (paths.DATA_DIR / "ocr_runtime")
MARKER = "ocr-env.json"

#: 开发机的现成环境（lab/.venv 优先，保持旧行为）
_DEV_VENV = Path(__file__).resolve().parent.parent / "lab" / ".venv" / "Scripts" / "python.exe"


class WheelSpec:
    """一个待下载 wheel 的元数据（PyPI JSON API 解析出的权威下载地址）。"""

    def __init__(self, project: str, version: str, filename: str, md5: str, url: str, size: int):
        self.project = project
        self.version = version
        self.filename = filename
        self.md5 = md5
        self.url = url          # files.pythonhosted.org 权威地址
        self.size = size        # 字节（JSON API 直接给，不用 HEAD）

    @property
    def url_tuna(self) -> str:
        """清华 TUNA 镜像同路径（PyPI 的 /packages/<源>/... 结构完全一致）。"""
        marker = "https://files.pythonhosted.org/packages/"
        if self.url.startswith(marker):
            return "https://pypi.tuna.tsinghua.edu.cn/packages/" + self.url[len(marker):]
        return self.url


def _resolve_wheel(project: str, version: str | None,
                   py_tag: str | None = None) -> WheelSpec:
    """解析 wheel；``py_tag=None`` 时用当前解释器的 cpXX。"""
    py_tag = py_tag or f"cp{sys.version_info.major}{sys.version_info.minor}"
    """从 PyPI JSON API 解析出匹配当前平台的 wheel。

    ``py_tag`` 非空时优先选 ``cpXX-cpXX-win_amd64``（精确 CPython ABI），
    其次 ``abi3``，最后 ``py3-none-any``；**排除** free-threaded（``cpXXt``），
    本程序用的是标准 GIL 构建。
    """
    api = f"https://pypi.org/pypi/{project}/{version}/json" if version \
        else f"https://pypi.org/pypi/{project}/json"
    socket.setdefaulttimeout(15)
    req = urllib.request.Request(api, headers={"User-Agent": "TonyDash-StudyOS/1.5"})
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read())
    if version is None:
        version = data["info"]["version"]
    ft_tag = f"{py_tag}t-"
    candidates = [f for f in data["urls"]
                  if f["filename"].endswith(".whl")
                  and ("win_amd64" in f["filename"] or f["filename"].endswith("py3-none-any.whl"))]
    best: tuple[int, dict] | None = None  # (优先级, 文件)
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
        raise RuntimeError(f"{project} {version}: 没有适配本机 Python 的 wheel")
    f = best[1]
    return WheelSpec(project, version, f["filename"],
                     f["digests"].get("md5", ""), f["url"], f["size"])


def probe() -> tuple[bool, str]:
    """三层探测：下载目录 → lab/.venv → 都没有。

    返回 ``(可用, 说明)``；``说明`` 在不可用时给 UI 当提示文案。
    """
    # 1) 运行时目录已有完整环境
    if (RUNTIME_DIR / MARKER).is_file():
        return True, "RapidOCR 可用（已随程序安装的 OCR 组件）"
    # 2) 开发机 lab/.venv（保持旧行为，打包版用户机没有这个目录）
    if _DEV_VENV.is_file():
        ok, why = lab_ocr.status(refresh=True)
        if ok:
            return True, why
    return False, "OCR 组件尚未安装。点「识别截图」会自动下载（约 72 MB），或改用粘贴文本 / CSV / Excel 导入。"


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


def build_plan() -> EnvPlan:
    """组装下载计划（每个 wheel 的版本与校验值都从 PyPI 现查）。"""
    py_tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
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
    total = 0
    for project, version, tag in spec_projects:
        w = _resolve_wheel(project, version, tag)
        wheels.append(w)
        total += w.size
    return EnvPlan(wheels, total)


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
                 on_error: Callable[[str], None] | None = None):
        self.on_stage = on_stage or (lambda t: None)
        self.on_file = on_file or (lambda n, i, t: None)
        self.on_progress = on_progress or (lambda d, t: None)
        self.on_speed = on_speed or (lambda bps: None)
        self.on_error = on_error or (lambda t: None)
        self.cancelled = False
        self._last_error = ""

    # -- 主入口 ---------------------------------------------------------
    def run(self) -> bool:
        """执行安装。**幂等**：runtime 目录已有完成标记时直接返回 True，
        不重复下载（防止「装完再点识别又开始下载」）。"""
        if (RUNTIME_DIR / MARKER).is_file():
            activate_runtime()
            return True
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
        tmp = RUNTIME_DIR / "_downloads"
        tmp.mkdir(exist_ok=True)

        self.on_stage("正在解析组件版本…")
        plan = build_plan()

        # -- 下载 --
        self.on_stage("正在下载 OCR 组件")
        done_total = 0
        downloaded: list[tuple[WheelSpec, Path]] = []
        for idx, spec in enumerate(plan.wheels, 1):
            if self.cancelled:
                return False
            self.on_file(spec.filename, idx, len(plan.wheels))
            dest = tmp / spec.filename
            size = self._download(spec, dest, done_total, plan.total_bytes)
            done_total += size
            downloaded.append((spec, dest))

        # -- 校验 + 解压 --
        self.on_stage("正在解压组件…")
        for idx, (spec, dest) in enumerate(downloaded, 1):
            if self.cancelled:
                return False
            self.on_file(spec.filename, idx, len(downloaded))
            if spec.md5:
                got = hashlib.md5(dest.read_bytes()).hexdigest()
                if got != spec.md5:
                    raise RuntimeError(f"{spec.filename} 校验失败（下载不完整，请重试）")
            with zipfile.ZipFile(dest) as z:
                z.extractall(RUNTIME_DIR)

        # -- 标记完成 --
        (RUNTIME_DIR / MARKER).write_text(json.dumps({
            "installed": [w.filename for w, _ in downloaded],
            "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        shutil.rmtree(tmp, ignore_errors=True)
        self.on_stage("安装完成")
        activate_runtime()
        return True

    # -- 下载单个 wheel（镜像回退 + 速度回调 + 取消）----------------------
    def _download(self, spec: WheelSpec, dest: Path,
                  done_before: int, grand_total: int) -> int:
        last_err: Exception | None = None
        for url in (spec.url_tuna, spec.url):
            if self.cancelled:
                return 0
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "TonyDash-StudyOS/1.5"})
                with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as fh:
                    total = int(resp.headers.get("Content-Length") or spec.size)
                    got = 0
                    import time
                    stamp_last = time.monotonic()
                    got_last = 0
                    while True:
                        if self.cancelled:
                            return 0
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
                        got += len(chunk)
                        self.on_progress(done_before + got, max(grand_total, done_before + got))
                        now = time.monotonic()
                        if now - stamp_last >= 0.5:
                            self.on_speed((got - got_last) / (now - stamp_last))
                            stamp_last, got_last = now, got
                return got
            except Exception as exc:  # noqa: BLE001 - 换下一个镜像
                last_err = exc
                continue
        raise RuntimeError(f"下载 {spec.filename} 失败：{last_err}")
