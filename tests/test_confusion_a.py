"""Confusion batch A (docs/CONFUSION-BACKLOG.md rows 7, 9, 10, 11, 1): source-level and endpoint checks."""
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent


def _t(rel):
    return (REPO / rel).read_text(encoding="utf-8")


def test_row7_server_error_names_a_real_control_and_the_toast_offers_it():
    serve = _t("scripts/serve.py")
    assert "Help > Report a problem" not in serve
    assert "Settings > Save diagnostic report" in serve
    assert "Save diagnostic report" in _t("ui/js/views/pages.js")           # the control it names exists
    core = _t("ui/js/core.js")
    assert "data.internal" in core and "go('settings')" in core               # one click from the notice


# ---- row 9: Sources "Restore" button, same code as `python scripts/sources.py restore` ----
import json
import threading
import urllib.error
import urllib.request

import pytest


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve

    monkeypatch.setattr(serve, "QUIET", True)
    monkeypatch.setattr(serve, "recheck_async", lambda project, key: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _post(base, path, body, project):
    req = urllib.request.Request(f"{base}{path}?project={project}", method="POST",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _sidecar(name):
    import sources
    side = sources.cache() / (name + ".json")
    side.parent.mkdir(parents=True, exist_ok=True)
    side.write_text(json.dumps({"url": "https://v.example/" + name}), encoding="utf-8")


def test_row9_restore_endpoint_refetches_a_missing_shared_document(server, empty, monkeypatch):
    import sources
    _sidecar("gone.pdf")
    got = []
    monkeypatch.setattr(sources, "fetch", lambda url, name=None, **k: got.append((url, name)) or {})
    code, body = _post(server, "/api/sources/restore", {"path": "../../etc"}, empty)       # a path in the body is ignored, never used
    assert code == 200 and "error" not in body
    assert got == [("https://v.example/gone.pdf", "gone.pdf")]
    assert body["restore"] == {"got": 1, "failed": 0, "failures": []}


def test_row9_restore_endpoint_reports_a_failed_fetch(server, empty, monkeypatch):
    import sources
    _sidecar("bad.pdf")

    def boom(url, name=None, **k):
        raise OSError("offline")
    monkeypatch.setattr(sources, "fetch", boom)
    code, body = _post(server, "/api/sources/restore", {}, empty)
    assert code == 200 and body["restore"]["failed"] == 1 and "bad.pdf" in body["restore"]["failures"][0]


def test_row9_ui_has_a_button_not_a_shell_command():
    pages = _t("ui/js/views/pages.js")
    assert "python scripts/sources.py" not in pages and "src-copy" not in pages
    assert "src-restore" in pages and "/api/sources/restore" in pages
