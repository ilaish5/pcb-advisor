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


# ---------------------------------------------------------------- E-#3: the New project dialog

import pathlib
import re
import shutil
import subprocess

UI_DIR = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"


def test_projects_api_carries_the_one_name_rule(server):
    import workspace
    s, p = call(server, "GET", "/api/projects")
    assert p["name_rule"] == workspace.NEW_NAME_RULE
    assert re.fullmatch(p["name_pattern"], "temp logger") and not re.fullmatch(p["name_pattern"], "שלום")


def _js_problem(name, rule, pattern):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = (UI_DIR / "shell.js").read_text(encoding="utf-8")
    fn = re.search(r"function newNameProblem\(.*?\n\}\n", src, re.S).group(0)
    prog = ("let NAME_RULE = %s, NAME_PATTERN = %s;\n" % (json.dumps(rule), json.dumps(pattern)) + fn
            + "\nconsole.log(JSON.stringify(newNameProblem(%s)));" % json.dumps(name))
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_validator_matches_server_rule():
    import workspace
    for name in ("temp logger", "A-1_b", "שלום", "bad/name", "---", "   ", "", "Ünï"):
        want = workspace.new_name_problem(name)
        got = _js_problem(name, workspace.NEW_NAME_RULE, workspace.NEW_NAME_PATTERN)
        assert (got is None) == (want is None), name
        if want and want != "Give the project a name":
            assert got == workspace.NEW_NAME_RULE


def test_dialog_stays_open_and_shows_rule_inline():
    core = (UI_DIR / "core.js").read_text(encoding="utf-8")
    ask = re.search(r"function askText\(.*?\n\}", core, re.S).group(0)
    assert "o.validate" in ask and "o.submit" in ask
    assert "preventDefault" in ask, "an error keeps the dialog open"
    assert 'role="alert"' in ask
    shell = (UI_DIR / "shell.js").read_text(encoding="utf-8")
    nw = re.search(r"onAct\('newproj'.*?\n\}\);", shell, re.S).group(0)
    assert "validate: newNameProblem" in nw and "submit:" in nw
    assert nw.index("submit:") < nw.index("api('/api/projects/new'"), "the create call runs inside the dialog, so its error is shown there"
