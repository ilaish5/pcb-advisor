"""NEW-1 (live 12/12): a non-stage page remembered for a project (Sources, Skills, Settings) or an unknown page name
must never lock the project out; a render error falls back to the default page and drops the remembered one."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def test_chat_chips_do_not_read_the_stage_of_a_non_stage_page():
    js = (REPO / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    fn = js[js.index("function chatSuggestionItems"):]
    fn = fn[:fn.index("\n}\n")]
    assert not re.search(r"(!==|===)\s*here\.id\b", fn), "chatSuggestionItems compares with here.id where here can be undefined"


def test_boot_falls_back_when_the_first_render_fails():
    js = (REPO / "ui" / "js" / "boot.js").read_text(encoding="utf-8")
    assert "lsDel(MAIN_KEY + PROJECT)" in js


def test_every_page_opens_after_a_reload_in_a_real_browser():
    if not (shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0):
        pytest.skip("node or its playwright module is not available")
    e2e = REPO / "tests" / "e2e_js"
    srv = subprocess.Popen([sys.executable, str(e2e / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(e2e / "nonstage_reload.js"), url], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
