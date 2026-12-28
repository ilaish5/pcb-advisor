"""W17 (3/3): on the Layout page the open chip panel and the open Findings body float over the drawing, so the drawing keeps its size.
Real UI server (tests/e2e_js/chat_stream_server.py), Chromium through node Playwright (tests/e2e_js/layout_panels.js) at 1600x1000 and 1366x768
with a synthetic board drawing, 25 warnings of mixed kinds and 20 findings. Skipped only when node or its playwright module is absent."""
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

JS = pathlib.Path(__file__).resolve().parent / "e2e_js"


def _node_ok():
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def test_the_drawing_keeps_its_size_with_a_panel_open(tmp_path):
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        shots = tmp_path / "shots"
        shots.mkdir()
        r = subprocess.run(["node", str(JS / "layout_panels.js"), url, str(shots)], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
