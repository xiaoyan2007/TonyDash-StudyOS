"""Probe: WordbookStore.import_from() 逐条 add() → 每条都整文件重写（O(n^2)）。"""
import sys, tempfile, time, json
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.wordbook.store import WordbookStore

d = Path(tempfile.mkdtemp(prefix="imp_"))
src = d / "src.json"
n = 400
src.write_text(json.dumps({"schema": 1, "entries": [
    {"word": f"w{i}", "norm": f"w{i}", "found": True, "trans": []} for i in range(n)]}), encoding="utf-8")

t0 = time.monotonic()
st = WordbookStore(d / "wb.json")
added = st.import_from(src)
dt = time.monotonic() - t0
print(f"导入 {n} 条耗时 {dt:.2f}s  (added={added})")

# 对照：一次成型写入
t0 = time.monotonic()
st2 = WordbookStore(d / "wb2.json")
st2.data["entries"] = json.loads(src.read_text(encoding="utf-8"))["entries"]
st2.save()
print(f"一次性写入同样 {n} 条耗时 {time.monotonic()-t0:.3f}s")
