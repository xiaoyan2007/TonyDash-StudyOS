"""Probe: 两个 WordbookStore 实例指向同一文件时，后保存者用自己过期的内存副本覆盖前者。"""
import sys, tempfile, threading
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.wordbook.store import WordbookStore
from campus_planner.labkit.wordbook.models import WordEntry

d = Path(tempfile.mkdtemp(prefix="wb_"))
p = d / "wordbook.json"
s1 = WordbookStore(p)
s2 = WordbookStore(p)

s1.add(WordEntry(word="alpha", norm="alpha"))
print("s1 add alpha 后文件:", [e.word for e in s1.entries()])
s2.add(WordEntry(word="beta", norm="beta"))
print("s2 add beta  后文件:", [e.word for e in s2.entries()], "  <- alpha 消失了")
s3 = WordbookStore(p)
print("重新读文件:", [e.word for e in s3.entries()])

# 并发写入（两个线程各写各的）
s4 = WordbookStore(p); s5 = WordbookStore(p)
barrier = threading.Barrier(2)
def w(store, word):
    barrier.wait()
    store.add(WordEntry(word=word, norm=word))
t1 = threading.Thread(target=w, args=(s4, "gamma")); t2 = threading.Thread(target=w, args=(s5, "delta"))
t1.start(); t2.start(); t1.join(); t2.join()
print("并发写后文件:", [e.word for e in WordbookStore(p).entries()])
