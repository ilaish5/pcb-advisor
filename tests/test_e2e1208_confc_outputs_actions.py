"""Confusion 4: the Outputs row actions stay visible at 1036 px and Download has a text label.
Static checks always run; the browser check (Chromium through node Playwright, 1036x768) runs only when node and its playwright module exist."""
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tests" / "e2e_js"
OUT_JS = (ROOT / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
OUT_CSS = (ROOT / "ui" / "styles" / "outputs.css").read_text(encoding="utf-8")


def test_download_has_a_text_label_in_both_row_kinds():
    anchors = re.findall(r'<a class="btn[^"]*out-dl"[^>]*>(.*?)</a>', OUT_JS)
    assert len(anchors) == 2                        # a file row and a row of a folder's file list
    assert all("Download</span>" in a for a in anchors)


def test_the_actions_wrap_and_are_always_shown():
    rule = re.search(r"\.out-tbl \.row-acts\{[^}]*\}", " ".join(re.findall(r"\.out-tbl \.row-acts\{[^}]*\}", OUT_CSS)))
    css = " ".join(re.findall(r"\.out-tbl \.row-acts\{[^}]*\}", OUT_CSS))
    assert rule and "flex-wrap:wrap" in css and "opacity:1" in css
    assert re.search(r"\.out-tbl td:last-child\{[^}]*white-space:normal", OUT_CSS)


def _node_ok():
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def test_actions_are_inside_the_table_at_1036_px(tmp_path):
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(JS / "outputs_actions.js"), url, str(tmp_path)], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
