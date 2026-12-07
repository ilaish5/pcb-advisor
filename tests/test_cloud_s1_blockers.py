"""Cloud round 4/12, stream 1: the blockers (R1, R2, O1) run for real, and one safety net over every UI script."""
import json
import pathlib
import shutil
import subprocess
import sys
import threading
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
UNCHECKED = '{"line": "L", "verify": "unchecked", "issues": "no pins of this part on a sheet to check"}'


@pytest.mark.parametrize("path", sorted(str(p.relative_to(ROOT)) for p in (ROOT / "ui" / "js").rglob("*.js")))
def test_every_file_under_ui_js_parses(path):
    """R1: a literal newline inside a string killed the whole Idea page. node --check on every script the page loads."""
    if not NODE:
        pytest.skip("node is not installed")          # as every other node test of the suite: a machine without node cannot run this check
    r = subprocess.run([NODE, "--check", str(ROOT / path)], capture_output=True, text=True)
    assert r.returncode == 0, path + "\n" + r.stderr


def test_no_literal_control_character_where_an_escape_was_meant():
    """R1/R2 class: a literal backspace or form feed inside a regex or string of the product code (a tab, CR and LF are line layout)."""
    bad = []
    for sub in ("scripts", "ui"):
        for p in (ROOT / sub).rglob("*"):
            if p.suffix not in (".py", ".js") or ".venv" in p.parts:
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
                if "\x08" in line:
                    bad.append(f"{p.relative_to(ROOT)}:{n} backspace")
    assert not bad, bad


def test_an_agent_constraint_note_that_says_assumed_ends_with_the_assumed_flag(empty):
    """R2: the real path (the registered idea.constrain action an agent sends); the word boundary must be a regex \\b, not a backspace byte."""
    import constraints
    import store
    action = {"type": "idea.constrain", "op": "add", "item": {"kind": "mounting_hole", "note": "Assumed from the idea text"}}
    constraints._idea_constrain(empty, action, {})
    items = constraints.validate(store.load_idea_working(empty).get("constraints"))["items"]
    assert items and items[-1]["by"] == "agent" and items[-1]["status"] == "proposed"
    assert items[-1].get("assumed") is True
    plain = dict(action, item=dict(action["item"], note="from the datasheet"))
    constraints._idea_constrain(empty, plain, {})
    items = constraints.validate(store.load_idea_working(empty).get("constraints"))["items"]
    assert not items[-1].get("assumed")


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


def _state(server, project):
    with urllib.request.urlopen(f"{server}/api/state?project={project}", timeout=20) as r:
        return r.status, json.loads(r.read())


def test_state_survives_a_turn_that_ran_a_check_which_checked_nothing(server, empty):
    """O1: a turns-log call whose verify_part.py result is "unchecked" builds a skip chip with no `script` key; /api/state used to die with KeyError."""
    import session
    import store
    sid = session.load_index(empty)[0]["id"] if session.load_index(empty) else session.create(empty)["id"]
    ts = "2026-12-04T10:00:00"
    session.append(empty, sid, {"role": "agent", "ts": ts, "text": "I looked at the pins.", "tools": []})
    session.append(empty, sid, {"role": "agent", "ts": "2026-12-04T10:01:00", "text": "Second.", "tools": []})
    ts2 = "2026-12-04T10:01:00"
    calls = lambda part, res: [{"tool": "run_command", "input": {"command": f"python scripts/skills/verify_part.py demo {part}"}, "result": res}]
    log = store.pdir(empty) / "turns-log.jsonl"
    log.write_text(json.dumps({"ts": ts, "calls": calls("U1", UNCHECKED)}) + "\n" +
                   json.dumps({"ts": ts2, "calls": calls("U2", '{"verify": "pass"}')}) + "\n", encoding="utf-8")
    status, st = _state(server, empty)
    assert status == 200
    chat = {m["ts"]: m for m in st["chat"]} if "chat" in st else {}
    assert chat, list(st)
    # a check that checked nothing is never a check and never a green tick
    assert not [t for t in chat[ts]["tools"] if t.get("check") or t.get("st") == "ok"]
    # a real run is still backfilled as a check
    assert [t for t in chat[ts2]["tools"] if t.get("check") and t["script"] == "verify_part.py"]


def test_one_malformed_chip_cannot_take_the_state_page_down(monkeypatch):
    import model
    monkeypatch.setattr(model, "_turn_check_chips", lambda project: {"t1": [{"st": "ok", "check": True}], "t2": [{"st": "ok", "script": "a.py", "check": True}]})
    chat = [{"role": "agent", "ts": "t1", "tools": []}, {"role": "agent", "ts": "t2", "tools": []}]
    out = model.backfill_check_chips("p", chat)
    assert out[0]["tools"] == [] and out[1]["tools"][0]["script"] == "a.py"
