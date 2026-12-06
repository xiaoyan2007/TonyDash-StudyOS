
import json, sys, time
T0 = time.monotonic()
for i in range(4):
    sys.stderr.write("PROGRESS " + json.dumps({"percent": (i+1)*20,
        "text": "emitted_at=%.3f" % (time.monotonic() - T0)}) + "\n")
    sys.stderr.flush()
    time.sleep(0.6)
sys.stdout.write(json.dumps({"ok": True, "results": []}))
