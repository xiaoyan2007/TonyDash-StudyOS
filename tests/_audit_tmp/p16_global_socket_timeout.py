"""Probe: ocr_env._resolve_wheel() 里的 socket.setdefaulttimeout(15) 是全局副作用。"""
import sys, socket, urllib.request
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
print("调用前 socket.getdefaulttimeout() =", socket.getdefaulttimeout())
from campus_planner import ocr_env
def fake(req, timeout=None):
    raise SystemExit("stop")
urllib.request.urlopen = fake
try:
    ocr_env._resolve_wheel("six", None, None)
except SystemExit:
    pass
except Exception as e:
    print("exc", type(e).__name__, e)
print("调用后 socket.getdefaulttimeout() =", socket.getdefaulttimeout())
print("=> 结论: 一次组件版本解析就把整个进程的 socket 默认超时改成 15 秒")
