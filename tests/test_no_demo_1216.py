"""Item 2 of 16/12: the server never makes a project the student did not ask for. With no project on disk, starting the server
(serve.main, the real process) and opening the page make nothing; the page's empty start ("Create a project"), New project and
Restore work from there. A project named on the command line is still made at start; an existing 'demo' folder is never touched."""
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
E2E = pathlib.Path(__file__).resolve().parent / "e2e_js"


def _req(base, path, body=None):
    req = urllib.request.Request(base + path, method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if path.startswith("/api/") else raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _folders(home):
    d = home / "projects"
    return sorted(p.name for p in d.iterdir() if p.is_dir() and not p.name.startswith(".")) if d.is_dir() else []


class Served:
    def __init__(self, home, *args):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"), PCB_ADVISOR_CONFIG=str(home / "config.json"))
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "pcb.py"), "serve", *args, "--port", str(self.port), "--no-browser", "--quiet"],
                                     env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.base = f"http://127.0.0.1:{self.port}"
        for _ in range(120):
            try:
                urllib.request.urlopen(self.base + "/api/projects", timeout=1)
                return
            except Exception:
                if self.proc.poll() is not None:
                    raise AssertionError(self.proc.stdout.read())
                time.sleep(0.25)
        raise AssertionError("the server did not start")

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            self.proc.kill()


@pytest.fixture
def served(tmp_path):
    started = []

    def start(*args):
        s = Served(tmp_path, *args)
        started.append(s)
        return s
    yield start
    for s in started:
        s.stop()


def test_a_start_with_no_project_makes_nothing_and_every_call_of_the_empty_page_answers(served, tmp_path):
    srv = served()
    assert _folders(tmp_path) == []                                          # main() made no 'demo'
    code, page = _req(srv.base, "/")
    assert code == 200 and "<html" in page.lower()
    code, listed = _req(srv.base, "/api/projects")                           # the one call boot.js makes before bootNoProject()
    assert code == 200 and listed["projects"] == [] and listed["default"] is None and listed["archive"] == []
    for path in ("/api/state", "/api/sessions", "/api/readiness", "/api/altium", "/api/state?project=demo"):     # a stale tab or an old link
        code, body = _req(srv.base, path)
        assert code == 404 and body["project_missing"] is True, path
    for path in ("/api/config", "/api/skills", "/api/update"):                # what needs no project still answers
        assert _req(srv.base, path)[0] == 200, path
    assert _req(srv.base, "/api/log/client", {"message": "x"})[0] == 200
    code, body = _req(srv.base, "/api/chat", {"text": "hi"})                 # a POST for a project that is not there: an answer, no folder
    assert code == 404 and body["project_missing"] is True
    assert _folders(tmp_path) == []
    code, made = _req(srv.base, "/api/projects/new", {"name": "Start Board", "layers": 2})      # "Create a project" with no ?project=
    assert code == 200 and made["created"] == "Start-Board" and _folders(tmp_path) == ["Start-Board"]
    assert _req(srv.base, "/api/state?project=Start-Board")[0] == 200
    code, arch = _req(srv.base, "/api/projects/archive", {"name": "Start-Board"})
    assert code == 200 and arch["default"] is None and _folders(tmp_path) == []          # the page goes to "/": "Create a project" again
    code, back = _req(srv.base, "/api/projects/unarchive", {"name": "Start-Board"})        # Restore from the empty start page
    assert code == 200 and back["restored"] == "Start-Board" and _folders(tmp_path) == ["Start-Board"]
    srv.stop()
    assert "demo" not in _folders(tmp_path)


def test_a_project_named_on_the_command_line_is_made_at_start(served, tmp_path):
    served("--project", "Bench Board")
    assert _folders(tmp_path) == ["Bench-Board"]


def test_an_existing_demo_folder_is_kept_as_it_is_and_opened(home, served):
    import project
    project.ensure("demo")
    (home / "projects" / "demo" / "notes.md").write_text("mine", encoding="utf-8")
    srv = served()
    code, listed = _req(srv.base, "/api/projects")
    assert code == 200 and [p["name"] for p in listed["projects"]] == ["demo"] and listed["default"] == "demo"
    assert (home / "projects" / "demo" / "notes.md").read_text(encoding="utf-8") == "mine" and _folders(home) == ["demo"]


def _node_ok():
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def test_the_empty_start_page_in_the_browser_makes_only_the_project_the_student_creates():
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(E2E / "no_project_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "150"})
    try:
        url = srv.stdout.readline().strip()
        home = pathlib.Path(srv.stdout.readline().strip())
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(E2E / "no_project_start.js"), url], capture_output=True, text=True, timeout=140)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
        assert _folders(home) == ["Start-Board"]                 # before 16/12 the POST of New project also made 'demo' (its conversation)
    finally:
        srv.kill()
