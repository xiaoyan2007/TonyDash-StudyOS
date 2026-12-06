"""Probe: audio.save() 共用固定名 .mp3.part → 并发保存同一词时
一个线程 replace 掉临时文件后，另一个线程 replace 抛 FileNotFoundError。"""
import sys, tempfile, threading, time
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.wordbook.audio import AudioStore

root = Path(tempfile.mkdtemp(prefix="aud4_"))
st = AudioStore(root)
errs = []
def worker(tag):
    try:
        st.save("hello", "uk", (tag.encode() * 4096))
    except Exception as e:
        errs.append(f"{tag}: {type(e).__name__}: {e}")

# 精确复现竞态：B 在 A 写完并 replace 之后才 replace
orig_write = None
import pathlib
data_a = b"A" * 4096
data_b = b"B" * 4096
path = st.path_for("hello", "uk")
path.parent.mkdir(parents=True, exist_ok=True)
tmp = path.with_suffix(".mp3.part")
tmp.write_bytes(data_a)
tmp.replace(path)          # A 完成
try:
    tmp.replace(path)      # B 之后再 replace 同名临时文件
except Exception as e:
    print("B 的 replace 失败:", type(e).__name__, ":", e)
print("最终文件大小:", path.stat().st_size)
