"""U02: the chat thread must never go blank / squeeze while an answer streams. Real UI server with a stub engine (tests/e2e_js/chat_stream_server.py),
driven by Chromium through node Playwright (tests/e2e_js/chat_stream.js) at 1280x800 and 900x700, scrolling the thread up mid-turn."""
import pathlib
import shutil
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
JS = HERE / "e2e_js"


def _node_ok():
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def test_the_thread_stays_visible_while_an_answer_streams(tmp_path):
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**__import__("os").environ, "U02_LIFETIME": "90"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        shots = tmp_path / "shots"
        shots.mkdir()
        r = subprocess.run(["node", str(JS / "chat_stream.js"), url, str(shots)], capture_output=True, text=True, timeout=80)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()


def test_no_ancestor_of_the_chat_thread_is_ever_scrolled():
    """focus() and scrollIntoView() scroll overflow:hidden ancestors; the chat pane then shows only its lower part or nothing (S6-19, S3-27)."""
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**__import__("os").environ, "U02_LIFETIME": "90"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), url
        r = subprocess.run(["node", str(JS / "chat_ancestor_scroll.js"), url], capture_output=True, text=True, timeout=80)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
