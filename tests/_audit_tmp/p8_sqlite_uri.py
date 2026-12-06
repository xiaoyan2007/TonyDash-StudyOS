"""Probe 8: sqlite read-only URI with a Windows path (backslashes / spaces / CJK).

offline.py:125  sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
The path is NOT URL-escaped and uses backslashes.
"""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

base = Path(tempfile.mkdtemp(prefix="offline_probe_"))
db = base / "ecdict.db"
conn = sqlite3.connect(str(db))
conn.execute("CREATE TABLE stardict (word TEXT, phonetic TEXT, definition TEXT,"
              " translation TEXT, pos TEXT, tag TEXT, exchange TEXT)")
conn.execute("INSERT INTO stardict VALUES ('hello','həˈləʊ','def','n. 你好','n.','','')")
conn.commit()
conn.close()

print("db path:", db)

for label, uri in [
    ("as written (backslashes)", f"file:{db}?mode=ro"),
    ("path with spaces", f"file:{Path(str(db) + ' x')}?mode=ro"),
]:
    try:
        c = sqlite3.connect(uri, uri=True)
        rows = c.execute("SELECT word FROM stardict").fetchall()
        print(f"{label:28s} -> OK rows={rows}")
        c.close()
    except Exception as exc:
        print(f"{label:28s} -> {type(exc).__name__}: {exc}")

# CJK dir
cjk = base / "中文 目录"
cjk.mkdir()
db2 = cjk / "ecdict.db"
c = sqlite3.connect(str(db2))
c.execute("CREATE TABLE stardict (word TEXT)")
c.execute("INSERT INTO stardict VALUES ('x')")
c.commit()
c.close()
try:
    c = sqlite3.connect(f"file:{db2}?mode=ro", uri=True)
    print("CJK path                   -> OK", c.execute("SELECT word FROM stardict").fetchall())
    c.close()
except Exception as exc:
    print("CJK path                   ->", type(exc).__name__, exc)
