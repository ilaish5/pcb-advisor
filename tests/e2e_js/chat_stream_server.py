"""Helper for test_e2e1208_u02: the real UI server with a stub engine that streams progress for several seconds. Prints the base URL."""
import os
import pathlib
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
home = tempfile.mkdtemp(prefix="u02-")
os.environ["PCB_ADVISOR_HOME"] = home
os.environ["PCB_ADVISOR_CONFIG"] = os.path.join(home, "config.json")
import workspace  # noqa: E402
workspace.load(reload=True)
import project as pm  # noqa: E402
pm.create("U02 Stream")
import serve  # noqa: E402
import model  # noqa: E402

for _n in filter(None, os.environ.get("P_EXPORTS", "").split(",")):      # files the real /api/export route should serve (lane P)
    _d = model.project_dir("U02 Stream") / "exports"
    _d.mkdir(parents=True, exist_ok=True)
    (_d / _n).write_bytes(b"x")

serve.QUIET = True
serve.recheck_async = lambda project, key: None
serve.compact_if_due = lambda p, s: None

SECTION = ("## Section %d\n\nA long paragraph about decoupling, nets and rules number %d. " + "Words that wrap over the column. " * 8
           + "\n\n- item one\n- item two with `code`\n\n```\nnet VCC -> C%d\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |")
LONG = "\n\n".join(SECTION % (i, i, i) for i in range(12))


def respond(model, message, history, backend=None, timeout=None, on_event=None, cancel=None, **_kw):
    for i in range(14):
        if on_event:
            on_event({"label": "Reading step %d" % i, "kind": "tool"})
        time.sleep(0.4)
    return {"reply": LONG, "actions": [], "steps": [], "provider": "fake", "seconds": 6, "usage": {}}


serve.agent.respond = respond
h = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
threading.Thread(target=h.serve_forever, daemon=True).start()
print("http://127.0.0.1:%d/?project=U02-Stream" % h.server_address[1], flush=True)
time.sleep(int(os.environ.get("U02_LIFETIME", "120")))
