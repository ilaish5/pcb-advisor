"""E2E 11/12 spot fixes (lane E2): last active project (E-#4)."""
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
    monkeypatch.setattr(serve, "compact_if_due", lambda p, s: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(base, method, path, body=None):
    req = urllib.request.Request(base + path, method=method,
                                 data=json.dumps(body).encode() if method == "POST" else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_server_reopens_last_active_project(server):
    s, r = call(server, "POST", "/api/projects/new", {"name": "temp logger"})
    assert s == 200, r
    made = r["created"]
    assert call(server, "GET", "/api/state?project=" + made)[0] == 200      # the page opened it
    s, p = call(server, "GET", "/api/projects")
    assert p["default"] == made, "a reload with no ?project= must reopen the last active project"


def test_last_project_gone_falls_back(server):
    import project as project_mod
    call(server, "POST", "/api/projects/new", {"name": "temp logger"})
    call(server, "GET", "/api/state?project=temp-logger")
    project_mod.move_to_archive("temp-logger")
    s, p = call(server, "GET", "/api/projects")
    assert p["default"] != "temp-logger"


def test_chat_without_project_is_refused(server):
    s, r = call(server, "POST", "/api/chat", {"text": "hello"})
    assert s == 400 and "project" in r["error"].lower()


def test_chat_for_other_project_than_header_is_refused(server):
    call(server, "POST", "/api/projects/new", {"name": "alpha"})
    s, r = call(server, "POST", "/api/chat?project=alpha", {"text": "hello", "project": "demo"})
    assert s == 409 and "project" in r["error"].lower()
