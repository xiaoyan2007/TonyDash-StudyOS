"""发音 mp3 的本地缓存。

设计要点（对齐调研结论）：

* 命名统一走 ``norm.lower()``，路径 ``<lab/_data/audio>/<口音>/<安全化后的词>.mp3``；
* **收藏时就把 mp3 存到本地**，之后离线也能播（这是用户明确要求「收藏时保存发音」）；
* 命中即不再请求网络；下载失败只返回 ``None``，绝不因为「没声音」打断收藏流程。
"""

from __future__ import annotations

import hashlib
import os
import tempfile

import re
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from ..common import paths

if TYPE_CHECKING:  # pragma: no cover - 仅类型提示，避免循环导入
    from .client import YoudaoClient
    from .models import WordEntry

#: Windows 文件名禁用字符
_UNSAFE = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_RE_WS = re.compile(r"\s+")
MAX_STEM = 80

#: 缓存里最多留多少个发音文件（L4）。旧实现只增不减，查一万个生词就能把
#: 磁盘塞满；这里按**最后修改时间**淘汰最旧的。
MAX_FILES = 2000
#: 缓存总体积上限（字节）。
MAX_BYTES = 200 * 1024 * 1024


def safe_stem(text: str) -> str:
    """把查询词变成安全的文件名主干。

    旧实现把 ``/ : * ? " < > |`` 全换成 ``_``，于是 ``a/b``、``a:b``、``a*b``
    都变成 ``a_b`` —— 三个不同的词共用同一个 mp3，下载其中一个发音会顶掉另外
    两个（L3）。现在保留可读部分，再补一段**哈希**做区分。
    """
    raw = str(text or "")
    stem = _UNSAFE.sub("_", raw).strip(" .")
    stem = _RE_WS.sub(" ", stem)
    if len(stem) > MAX_STEM:
        stem = stem[:MAX_STEM].rstrip()
    stem = stem or "audio"
    # 只有在「清洗后和原词不一致」时才需要哈希后缀，避免正常单词的
    # 文件名变得又长又难看。
    if stem != raw or _UNSAFE.search(raw):
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
        stem = f"{stem}-{digest}"
    return stem


class AudioStore:
    """发音缓存目录的门面。"""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root else paths.AUDIO_DIR

    # ------------------------------------------------------------------ 路径
    def path_for(self, norm: str, accent: str) -> Path:
        return self.root / (accent or "uk") / f"{safe_stem(norm)}.mp3"

    def rel_for(self, norm: str, accent: str) -> str:
        """相对 ``lab/_data/audio`` 的 POSIX 路径（写进单词本 JSON）。"""
        return f"{accent or 'uk'}/{safe_stem(norm)}.mp3"

    def resolve(self, rel: str) -> Path:
        """把单词本里记的相对路径还原成绝对路径（**不许越界**）。

        旧实现直接 ``self.root / rel``，单词本 JSON 里写
        ``../../../../Windows/win.ini`` 就能读出 root 之外的文件（M12）。
        现在把结果限制在 root 之内，越界一律当作不存在。
        """
        text = str(rel or "").replace("\\", "/").strip()
        if not text:
            return self.root
        candidate = (self.root / text)
        try:
            root = self.root.resolve()
            resolved = candidate.resolve()
        except OSError:
            return self.root
        if resolved != root and root not in resolved.parents:
            return self.root
        return resolved

    # ------------------------------------------------------------------ 读写
    def has(self, norm: str, accent: str) -> bool:
        path = self.path_for(norm, accent)
        return path.is_file() and path.stat().st_size > 0

    def read(self, norm: str, accent: str) -> bytes | None:
        path = self.path_for(norm, accent)
        try:
            data = path.read_bytes()
        except OSError:
            return None
        return data or None

    def save(self, norm: str, accent: str, data: bytes) -> Path:
        path = self.path_for(norm, accent)
        path.parent.mkdir(parents=True, exist_ok=True)
        # 旧实现用固定的 ``xxx.mp3.part`` 当临时名，两个线程同时存同一个词
        # 就会互相把对方的临时文件删掉/改名 ⇒ FileNotFoundError（M13）。
        # 现在用 mkstemp 生成唯一临时名。
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{path.stem}.", suffix=".mp3.part", dir=str(path.parent)
        )
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp_name, path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        self.prune(keep=path)
        return path

    # ------------------------------------------------------------------ 淘汰
    def prune(self, keep: Path | None = None) -> int:
        """把缓存控制在上限内，删掉最久没用的文件（L4）。

        返回删掉的文件数。``keep`` 里的文件一定保留（正在下载的那个）。
        """
        try:
            files = [p for p in self.root.rglob("*.mp3") if p.is_file()]
        except OSError:
            return 0
        if not files:
            return 0
        try:
            files.sort(key=lambda p: p.stat().st_mtime)
        except OSError:
            return 0
        removed = 0
        total = 0
        for path in files:
            try:
                total += path.stat().st_size
            except OSError:
                continue
        over_bytes = total > MAX_BYTES
        index = 0
        while index < len(files) and (len(files) - index > MAX_FILES or over_bytes):
            path = files[index]
            index += 1
            if keep is not None and path == keep:
                continue
            try:
                size = path.stat().st_size
                path.unlink()
                removed += 1
                total -= size
            except OSError:
                continue
            if total <= MAX_BYTES and len(files) - index <= MAX_FILES:
                break
        return removed

    def remove(self, norm: str, accents: tuple[str, ...] = ("uk", "us")) -> int:
        removed = 0
        for accent in accents:
            path = self.path_for(norm, accent)
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        return removed

    # ------------------------------------------------------------------ 下载
    def ensure(self, entry: WordEntry, client: YoudaoClient, accents: tuple[str, ...] = ("uk", "us"),
               on_progress: Callable[[int, str], None] | None = None) -> dict[str, str]:
        """确保这个词的发音在本地；返回更新后的 ``audio_files`` 映射。

        * 已经有本地文件 → 直接记录路径，不发请求；
        * 某个口音失败 → 换下一个口音（实测覆盖不对称）；
        * 全都失败 → 返回原样（界面隐藏发音按钮即可）。
        """
        files = dict(entry.audio_files or {})
        norm = entry.norm or entry.word
        for accent in accents:
            if self.has(norm, accent):
                files[accent] = self.rel_for(norm, accent)
        missing = [a for a in accents if a not in files and entry.voice_token(a)]
        if missing and client is not None:
            got = client.fetch_voice_any(entry, accents=tuple(missing), on_progress=on_progress)
            if got:
                accent, data = got
                self.save(norm, accent, data)
                files[accent] = self.rel_for(norm, accent)
        return files

    # ------------------------------------------------------------------ 统计
    def size(self) -> int:
        total = 0
        for path in self.root.rglob("*.mp3"):
            try:
                total += path.stat().st_size
            except OSError:
                pass
        return total

    def count(self) -> int:
        return sum(1 for _ in self.root.rglob("*.mp3"))

    def clear(self) -> int:
        removed = 0
        for path in self.root.rglob("*.mp3"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        return removed

    def describe(self) -> str:
        return f"{self.count()} 个发音文件，共 {self.size() / 1024:.0f} KB"
