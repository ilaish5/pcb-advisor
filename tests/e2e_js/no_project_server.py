"""Helper for test_small_ui_1215: the real UI server on an empty projects folder (no project at all). Prints the base URL."""
import os
import pathlib
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
home = tempfile.mkdtemp(prefix="noproj-")
os.environ["PCB_ADVISOR_HOME"] = home
os.environ["PCB_ADVISOR_CONFIG"] = os.path.join(home, "config.json")
import workspace  # noqa: E402
workspace.load(reload=True)
import serve  # noqa: E402

serve.QUIET = True
serve.recheck_async = lambda project, key: None
serve.compact_if_due = lambda p, s: None
h = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
threading.Thread(target=h.serve_forever, daemon=True).start()
print("http://127.0.0.1:%d/" % h.server_address[1], flush=True)
print(home, flush=True)          # the second line: the workspace, so a test can look at what the page made on disk
time.sleep(int(os.environ.get("U02_LIFETIME", "120")))
