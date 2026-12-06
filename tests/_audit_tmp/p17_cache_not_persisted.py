"""Probe: QueryCache.put() 在没有淘汰时不会写盘 → 查询缓存实际上从不落盘。"""
import sys, tempfile, json
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.wordbook.store import QueryCache
from campus_planner.labkit.wordbook.models import WordEntry

d = Path(tempfile.mkdtemp(prefix="qc_"))
p = d / "queries.json"
cache = QueryCache(p, capacity=5000, ttl_days=30)

e = WordEntry(word="hello", norm="hello")
e.found = True
e.trans = []
cache.put(e)
print("put 后内存条目数:", cache.count())
print("文件存在:", p.exists())
print("文件内容:", p.read_text(encoding="utf-8") if p.exists() else "<无>")

# 重新打开（新进程/新会话）
cache2 = QueryCache(p, capacity=5000, ttl_days=30)
print("重新打开后条目数:", cache2.count(), "=> 缓存内容全部丢失" if cache2.count()==0 else "")
