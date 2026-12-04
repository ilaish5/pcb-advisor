"""Cloud round 4/12, stream 2 (server reliability): a real HTTP server over real files in a throwaway workspace."""
import json
import pathlib
import sys
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))

TORN = '{"a": "שלום"}\n{"a": "ש'.encode("utf-8")[:-1]       # the last line is cut inside the second byte of a Hebrew letter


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


def get(server, path):
    """(status, parsed JSON). A closed socket with no answer raises, which is the failure the tests look for."""
    try:
        with urllib.request.urlopen(server + path, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def proj(empty):
    return empty


# ---------------------------------------------------------------- S1

@pytest.mark.parametrize("name", ["proposals.jsonl", "bom-log.jsonl", "altium-log.jsonl", "library-log.jsonl", "sheet-log.jsonl"])
def test_s1_state_answers_when_a_log_ends_in_a_torn_hebrew_letter(server, proj, name):
    import workspace
    path = workspace.project_dir(proj) / name
    path.write_bytes(path.read_bytes() + TORN if path.exists() else TORN)
    before = path.read_bytes()
    code, body = get(server, f"/api/state?project={proj}")
    code2, _ = get(server, "/api/projects")
    assert (code, code2) == (200, 200) and body["project"] == proj
    assert path.read_bytes() == before, "reading must not rewrite the file"


def test_s1_read_jsonl_skips_only_the_torn_line_and_keeps_the_bytes(tmp_path):
    import store
    p = tmp_path / "x.jsonl"
    p.write_bytes(b'{"n": 1}\n' + TORN)
    assert store.read_jsonl(p) == [{"n": 1}, {"a": "שלום"}]
    assert p.read_bytes().endswith(TORN)
    p.write_bytes(b'{"n": 1}\n\xff\xfe\n{"n": 2}\n')           # garbage in the middle: skipped, the good lines stay
    assert store.read_jsonl(p) == [{"n": 1}, {"n": 2}]


def test_s1_append_after_a_torn_tail_does_not_lose_the_new_record(proj):
    import store
    import workspace
    path = workspace.project_dir(proj) / "bom-log.jsonl"
    path.write_bytes(TORN)
    store.append(proj, "bom-log.jsonl", {"ts": "t", "n": 7})
    assert {"ts": "t", "n": 7} in store.read_jsonl(path)
    assert path.read_bytes().startswith(TORN), "the torn bytes stay where they were"


def test_s1_chat_file_with_torn_tail_still_lists_and_loads(server, proj):
    import session
    import workspace
    sid = session.current(proj)
    path = workspace.project_dir(proj) / "chats" / f"{sid}.jsonl"
    path.write_bytes(b'{"role": "user", "text": "hi"}\n' + TORN)
    code, body = get(server, f"/api/state?project={proj}")
    assert code == 200
    assert session.load_chat(proj, sid)[0]["text"] == "hi"
    assert [r["messages"] for r in session.list_all(proj) if r["id"] == sid] == [2]


@pytest.mark.parametrize("name", ["project.json", "idea.json", "chats/index.json", "idea-draft.json"])
def test_s1_state_answers_when_a_json_file_is_not_utf8(server, proj, name):
    import workspace
    path = workspace.project_dir(proj) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xfe{")
    code, body = get(server, f"/api/state?project={proj}")
    # either the project opens (200) or the answer names the file; never a closed socket
    assert code == 200 or (code == 500 and pathlib.Path(name).name in body["error"])


def test_s1_an_unexpected_error_in_a_route_is_a_json_answer(server, proj, monkeypatch):
    import model
    monkeypatch.setattr(model, "build", lambda **k: (_ for _ in ()).throw(RuntimeError("boom")))
    code, body = get(server, f"/api/state?project={proj}")
    assert code == 500 and "RuntimeError" in body["error"] and "not changed" in body["error"]


def test_s1_an_unreadable_file_is_named_in_the_answer(server, proj):
    import workspace
    path = workspace.project_dir(proj) / "bom-log.jsonl"
    path.unlink(missing_ok=True)
    path.mkdir()                                            # a folder where the log should be: cannot be opened as a file
    code, body = get(server, f"/api/state?project={proj}")
    assert code == 500 and "bom-log.jsonl" in body["error"] and body.get("damaged")


# ---------------------------------------------------------------- S5

def test_s5_every_secret_kind_the_old_scrubber_caught_is_still_caught():
    """tests/fixtures/runlog_secret_cases.json was made by running the regex of the base commit over 584 texts (every key kind, every
    name=value form, texts that must stay readable). The new regex must give the same text for every one."""
    import runlog
    d = json.loads((pathlib.Path(__file__).parent / "fixtures" / "runlog_secret_cases.json").read_text(encoding="utf-8"))
    wrong = [c["text"] for c in d["cases"] if runlog.SECRET_TEXT.sub("[hidden]", c["text"]) != c["cleaned"]]
    assert not wrong, wrong[:5]
    for kind, secret in d["secrets"].items():
        assert secret not in runlog._clean(f"before {secret} after"), kind


def test_s5_the_scrubber_is_linear_on_long_word_strings():
    import time
    import runlog
    for text in ("a" * 12000, "token" * 3000, "a." * 6000, "x:" * 6000, "bearer " * 3000):
        t = time.time()
        runlog.SECRET_TEXT.sub("[hidden]", text)
        assert time.time() - t < 0.5, (text[:12], time.time() - t)


def test_s5_clean_cuts_before_it_scrubs_and_a_secret_at_the_cut_is_still_hidden():
    import time
    import runlog
    t = time.time()
    out = runlog._clean("a" * 300000)
    assert time.time() - t < 0.5 and out.endswith("...[+296000 chars]") and len(out) < 4100
    key = "sk-ant-" + "Z" * 40
    at_cut = "w " * 1990 + key + " " + "b" * 9000          # the key starts a few characters before the 4000-character cut
    out = runlog._clean(at_cut)
    assert "ZZZZZZZZZZ" not in out and "sk-ant" not in out and len(out) < 4100
    assert "[+" in out and out.rstrip().endswith("chars]")


def test_s5_a_real_server_answers_a_chat_message_of_300000_characters_in_normal_time(server, proj, monkeypatch):
    import time
    import serve
    monkeypatch.setattr(serve, "BACKEND", "external")
    big = "a" * 300000
    t = time.time()
    req = urllib.request.Request(f"{server}/api/chat?project={proj}", data=json.dumps({"text": big}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=60).read()
    except urllib.error.HTTPError:
        pass
    assert time.time() - t < 5
    t = time.time()
    code, _ = get(server, f"/api/state?project={proj}")
    assert code == 200 and time.time() - t < 2
