"""Probe 6: audio cache temp-file collision + resolve() path traversal.

(a) AudioStore.save() uses a deterministic temp name '<stem>.mp3.part' -> two
    concurrent saves of the same word share the temp file.
(b) AudioStore.resolve(rel) joins an unvalidated relative path -> '..'
    escapes the audio root.  rel comes from imported wordbook JSON.
"""
import sys
import threading
import time
from pathlib import Path

ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from campus_planner.labkit.wordbook.audio import AudioStore  # noqa: E402

root = Path(r"D:\Deskface\软件开发\tests\_audit_tmp\audio_probe")
store = AudioStore(root)

# (a) concurrent save -> same .part file
store.path_for("hello", "uk").parent.mkdir(parents=True, exist_ok=True)
barrier = threading.Barrier(2)
results = {}


def worker(tag, payload):
    barrier.wait()
    p = store.save("hello", "uk", payload)
    results[tag] = p.read_bytes()


t1 = threading.Thread(target=worker, args=("A", b"A" * 4096))
t2 = threading.Thread(target=worker, args=("B", b"B" * 4096))
t1.start()
t2.start()
t1.join()
t2.join()
final = store.path_for("hello", "uk").read_bytes()
print("A wrote:", len(results.get("A", b"")), "B wrote:", len(results.get("B", b"")))
print("final file bytes:", len(final), "all-A:", final == b"A" * 4096,
      "all-B:", final == b"B" * 4096)
print("=> mixed/corrupt content means the shared .part file was interleaved")

# (b) traversal
evil = store.resolve("../../../../Windows/win.ini")
print("resolve('../../../../Windows/win.ini') ->", evil)
print("inside audio root?:", str(evil).lower().startswith(str(root).lower()))
