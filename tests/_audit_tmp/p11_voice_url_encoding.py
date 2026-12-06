"""Probe 11: non-ASCII / unsafe characters in the Youdao voice token break the
mp3 URL (no percent-encoding in parser.build_voice_url).

parser.py:227-240  VOICE_URL.format(token=token)  -- token is inserted RAW.
A Chinese phrase has ukspeech == the phrase itself ("你好"), so the URL
contains raw non-ASCII characters.  urllib then raises UnicodeEncodeError,
which is a ValueError -- NOT an OSError -- so client._request's
"except (URLError, TimeoutError, OSError)" does not catch it and it escapes
fetch_voice()'s "except YoudaoError".

Local stub server is not even reached: the failure is in URL construction.
"""
import sys
import urllib.parse

ROOT = r"D:\Deskface\软件开发"
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from campus_planner.labkit.wordbook import parser as P  # noqa: E402
from campus_planner.labkit.wordbook.client import YoudaoClient, YoudaoError  # noqa: E402

print("--- 1) URL construction ---")
for token, accent in [("hello", "uk"), ("你好", "uk"), ("a b", "uk"),
                      ("c#sharp", "uk"), ("a&b", "uk")]:
    url = P.build_voice_url(token, accent)
    print(f"  token={token!r:12} -> {url}")

print()
print("--- 2) does urllib accept the raw non-ASCII URL? ---")
url = P.build_voice_url("你好", "uk")
try:
    req = urllib.request.Request(url, headers={"User-Agent": "x"})
    print("  Request built OK")
except Exception as exc:
    print("  Request build ->", type(exc).__name__, exc)

try:
    urllib.request.urlopen(url, timeout=5)
except Exception as exc:
    print("  urlopen ->", type(exc).__name__, exc,
          "| is OSError?", isinstance(exc, OSError),
          "| is ValueError?", isinstance(exc, ValueError))

print()
print("--- 3) does client.fetch_voice() swallow it? ---")
client = YoudaoClient(timeout=2, retries=0, min_interval=0)
try:
    res = client.fetch_voice("你好", "uk")
    print("  fetch_voice returned:", res)
except YoudaoError as exc:
    print("  fetch_voice -> YoudaoError (handled):", exc)
except Exception as exc:
    print("  fetch_voice -> UNHANDLED", type(exc).__name__, ":", exc)

print()
print("--- 4) same for '#' (fragment truncates the URL) ---")
url2 = P.build_voice_url("c#sharp", "uk")
print("  url:", url2)
parts = urllib.parse.urlsplit(url2)
print("  query seen by server:", parts.query, "(fragment dropped:", parts.fragment, ")")
