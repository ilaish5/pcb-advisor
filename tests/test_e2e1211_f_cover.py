"""F-cover: E-#8 (the Now names the waiting proposals and drops them) and the DFM lock (steps 2-4 follow the Gerber zip), in a real browser."""
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent


def test_now_count_and_dfm_lock_in_a_real_browser():
    if not (shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0):
        pytest.skip("node or its playwright module is not available")
    e2e = REPO / "tests" / "e2e_js"
    srv = subprocess.Popen([sys.executable, str(e2e / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(e2e / "e8_now_dfm.js"), url], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
