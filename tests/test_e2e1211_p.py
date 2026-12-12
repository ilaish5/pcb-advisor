"""Lane P (E2E 12/11 S7-S8): a click on Download gives a file AND a notice; the headers of every download route are right."""
import http.client
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.parse

import pytest

from test_server import server  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
JS = ROOT / "tests" / "e2e_js"


def _get(base, path):
    u = urllib.parse.urlparse(base)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    finally:
        c.close()


@pytest.mark.parametrize("name", ["demo_BOM_jlc.csv", "demo_CPL.csv", "demo_gerbers.zip"])
def test_p1_every_export_download_names_the_file_and_is_an_attachment(home, server, name):  # noqa: F811
    import model
    import project
    project.create("Pdl")
    d = model.project_dir("Pdl") / "exports"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(b"x")
    status, h, body = _get(server, "/api/export/" + name + "?project=Pdl")
    assert status == 200 and body == b"x"
    assert h["content-disposition"] == 'attachment; filename="' + name + '"; filename*=UTF-8\'\'' + name
    assert h["content-type"] == "application/octet-stream" and h["content-length"] == "1"


def test_p1_one_listener_names_the_downloaded_file_for_links_and_script_links():
    core = (UI / "js" / "core.js").read_text(encoding="utf-8")
    assert "a[download]" in core and "'Downloaded '" in core
    # the scripted downloads put their link in the document, so the same listener sees them
    assert "document.body.appendChild(a)" in (UI / "js" / "viewer.js").read_text(encoding="utf-8").split("function fileDownload")[1].split("\n}")[0]
    assert "document.body.appendChild(a)" in (UI / "js" / "views" / "bom.js").read_text(encoding="utf-8").split("function bomDownload")[1].split("\n}")[0]


def test_p2_make_anyway_words_zip_row_warning_and_no_record():
    if not shutil.which("node"):
        pytest.skip("node is not available")
    r = subprocess.run(["node", str(JS / "p_unfinished.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def test_p3_unfinished_board_dfm_page_in_the_browser():
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "90"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(JS / "p_dfm.js"), url], capture_output=True, text=True, timeout=85)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()


def test_p1_download_buttons_trigger_a_browser_download_and_a_notice():
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "90", "P_EXPORTS": "demo_BOM_jlc.csv,demo_CPL.csv,demo_gerbers.zip"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(JS / "p_download.js"), url], capture_output=True, text=True, timeout=85)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
