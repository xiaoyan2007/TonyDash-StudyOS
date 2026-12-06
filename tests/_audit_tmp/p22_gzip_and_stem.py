"""Probe: (1) client._open 的 gzip 分支只 catch OSError，损坏的 deflate 流会抛 zlib.error；
        (2) audio.safe_stem 把不同单词折叠成同一个文件名。"""
import sys, gzip, zlib
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))
from campus_planner.labkit.wordbook.audio import safe_stem

print("safe_stem('a/b') =", safe_stem("a/b"), " safe_stem('a:b') =", safe_stem("a:b"),
      " safe_stem('a*b') =", safe_stem("a*b"))
print("=> 三个不同的词共用同一个 mp3 文件名 -> 缓存串音")

import urllib.request, threading, http.server, socketserver
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", "10")
        self.end_headers()
        self.wfile.write(b"\x1f\x8b\x08\x00garbage")   # 头像 gzip 但内容损坏
    def log_message(self, *a): pass
srv = socketserver.TCPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
from campus_planner.labkit.wordbook.client import YoudaoClient
c = YoudaoClient(timeout=5, retries=0, min_interval=0)
try:
    c._open(f"http://127.0.0.1:{port}/x", accept="application/json")
    print("gzip 损坏 -> 没抛异常")
except Exception as e:
    print("gzip 损坏 -> 抛出:", type(e).__name__, ":", e)
    print("   是 OSError 吗?", isinstance(e, OSError), "(client.py:97 只 catch OSError)")
srv.shutdown()
