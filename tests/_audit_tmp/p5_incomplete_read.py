"""Probe 5: does a truncated HTTP response escape YoudaoClient._request's
retry/error handling?

http.client raises IncompleteRead (an HTTPException, NOT an OSError) when the
body is shorter than Content-Length.  client._request only catches
(URLError, TimeoutError, OSError) -> IncompleteRead escapes and no retry
happens.

Uses a local http.server stub (no real network).
"""
import http.server
import socketserver
import sys
import threading

ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from campus_planner.labkit.wordbook.client import YoudaoClient  # noqa: E402

HITS = {"n": 0}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        HITS["n"] += 1
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body) + 100))  # lie about length
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, *a):
        pass


class Server(socketserver.TCPServer):
    allow_reuse_address = True


srv = Server(("127.0.0.1", 0), Handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

client = YoudaoClient(timeout=3, retries=2, min_interval=0)
url = f"http://127.0.0.1:{port}/jsonapi?q=hello"
try:
    client.query_json("hello")
    print("no exception (unexpected)")
except Exception as exc:
    print("raised:", type(exc).__name__, "->", exc)
print("server hits:", HITS["n"], "(retries=2 means 3 attempts expected)")
srv.shutdown()
