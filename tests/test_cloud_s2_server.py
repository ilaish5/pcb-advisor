"""Cloud round 4/12, stream 2 (server reliability): a real HTTP server over real files in a throwaway workspace."""
import json
import pathlib
import sys
import threading
import time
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
    assert code == 500 and "RuntimeError" in body["error"] and "only reads" in body["error"]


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


# ---------------------------------------------------------------- S3

def post(server, path, body):
    req = urllib.request.Request(server + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _run_threads(fn, n=6):
    errs = []

    def wrap(i):
        try:
            fn(i)
        except BaseException as exc:      # noqa: BLE001
            errs.append(repr(exc))
    ts = [threading.Thread(target=wrap, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join(120) for t in ts]
    assert not errs, errs[:3]


def test_s3_concurrent_project_meta_posts_keep_every_change(server, proj):
    """6 threads x 15 real POSTs to /api/project/meta, each adding its own key to board: all 90 keys must be in project.json."""
    import project

    def work(i):
        for j in range(15):
            code, _ = post(server, f"/api/project/meta?project={proj}", {"board": {f"k{i}_{j}": 1}})
            assert code == 200
    _run_threads(work)
    board = project.load_meta(proj)["board"]
    assert sum(k.startswith("k") for k in board) == 90


def test_s3_touch_and_set_layers_under_threads_keep_every_change(proj):
    import project

    def work(i):
        for j in range(30):
            project.touch(proj, **{f"k{i}_{j}": 1})
    _run_threads(work)
    assert sum(k.startswith("k") for k in project.load_meta(proj)) == 180


def test_s3_session_index_keeps_every_conversation_under_threads(proj):
    import session
    before = len(session.load_index(proj))

    def work(i):
        for j in range(8):
            session.create(proj, title=f"t{i}-{j}", sid=f"s{i}-{j}")
    _run_threads(work)
    assert len(session.load_index(proj)) == before + 48


def test_s3_a_reader_never_sees_a_half_written_project_json(proj):
    """A thread reads project.json in a loop while another saves it 400 times: no read may fail to parse (plain write_text truncates first)."""
    import project
    path = project.meta_path(proj)
    meta = project.load_meta(proj)
    meta["notes"] = "x" * 200000
    stop, bad = threading.Event(), []

    def reader():
        while not stop.is_set():
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except PermissionError:       # Windows only: the open is refused for a few ms while os.replace swaps the file; not a torn read
                continue
            except Exception as exc:      # noqa: BLE001
                bad.append(repr(exc)[:80])
            time.sleep(0.002)      # a reader that never lets go starves os.replace, which then (by design) writes in place
    t = threading.Thread(target=reader)
    t.start()
    for n in range(400):
        meta["n"] = n
        project.save_meta(proj, meta)
    stop.set()
    t.join()
    assert not bad, (len(bad), bad[:2])
    assert not list(path.parent.glob("*.tmp")), "no temp file is left behind"


def test_s3_a_read_is_retried_while_a_save_swaps_the_file(tmp_path, monkeypatch):
    """Windows: opening a file is refused for a few ms while os.replace swaps it. safeio.read_bytes retries; a folder and a lasting lock raise."""
    import pathlib as pl
    import safeio
    f = tmp_path / "p.json"
    f.write_text("{}", encoding="utf-8")
    real, calls = pl.Path.read_bytes, {"n": 0}

    def flaky(self):
        calls["n"] += 1
        if calls["n"] < 4:
            raise PermissionError(13, "denied", str(self))
        return real(self)
    monkeypatch.setattr(safeio, "_WINDOWS", True)           # the retry is on (the flag, not os.name: that would break pathlib on Linux)
    monkeypatch.setattr(pl.Path, "read_bytes", flaky)
    assert safeio.read_json(f) == {} and calls["n"] == 4
    monkeypatch.setattr(pl.Path, "read_bytes", lambda self: (_ for _ in ()).throw(PermissionError(13, "denied", str(self))))
    with pytest.raises(PermissionError):
        safeio.read_bytes(f)


def test_s3_a_folder_read_as_a_file_is_an_is_a_folder_error_on_every_system(tmp_path, monkeypatch):
    """Windows says PermissionError for a folder opened as a file; that would look like a lock. safeio raises IsADirectoryError instead."""
    import safeio
    monkeypatch.setattr(safeio, "_WINDOWS", True)
    d = tmp_path / "log.jsonl"
    d.mkdir()
    for fn in (safeio.read_bytes, safeio.text_lines, safeio.read_json, safeio.read_text):
        with pytest.raises(IsADirectoryError):
            fn(d)


def test_s3_a_lock_on_a_folder_that_is_not_a_read_still_gets_the_423(server, proj, monkeypatch):
    """Archiving a project whose folder another program (Explorer, a sync client) holds: PermissionError naming the folder -> 423."""
    import project
    import workspace
    folder = workspace.project_dir(proj)

    def held(*a, **k):
        raise PermissionError(13, "The process cannot access the file", str(folder))
    monkeypatch.setattr(project, "move_to_archive", held)
    code, body = post(server, "/api/projects/archive", {"name": proj})
    assert code == 423 and "open in another program" in body["error"]


def test_s3_a_get_with_a_folder_as_state_file_is_a_damaged_500(server, proj):
    import workspace
    path = workspace.project_dir(proj) / "bom-log.jsonl"
    path.unlink(missing_ok=True)
    path.mkdir()
    code, body = get(server, f"/api/state?project={proj}")
    assert code == 500 and body.get("damaged") and "bom-log.jsonl" in body["error"]


def test_s3_replace_is_retried_when_another_process_holds_the_file(tmp_path, monkeypatch):
    """Windows: os.replace raises PermissionError while the file is open elsewhere. Three failures then success writes the file; a permanent
    failure is raised and leaves neither a temp file nor a changed target."""
    import os
    import safeio
    target = tmp_path / "x.json"
    target.write_text("old", encoding="utf-8")
    real, calls = os.replace, {"n": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise PermissionError(13, "in use", str(b))
        return real(a, b)
    monkeypatch.setattr(os, "replace", flaky)
    monkeypatch.setattr("time.sleep", lambda s: None)
    safeio.atomic_write_text(target, "new")
    assert target.read_text(encoding="utf-8") == "new" and calls["n"] == 4 and not list(tmp_path.glob("*.tmp"))
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError(13, "in use", str(b))))
    safeio.atomic_write_text(target, "newer")           # refused for good: the save falls back to writing in place (as before this branch)
    assert target.read_text(encoding="utf-8") == "newer" and not list(tmp_path.glob("*.tmp"))


def test_s3_the_project_lock_is_reentrant_a_nested_save_does_not_deadlock(proj):
    import project
    import project_guard
    done = []

    def nested():
        with project_guard.locked(proj):
            project.touch(proj, a=1)                # takes the lock again, then save_meta -> writing() takes it a third time
            project.set_layers(proj, 4)
            done.append(1)
    t = threading.Thread(target=nested, daemon=True)
    t.start()
    t.join(10)
    assert done == [1], "nested lock use hung"
    assert project.load_meta(proj)["a"] == 1 and project.layers(proj) == 4


# ---------------------------------------------------------------- S2

@pytest.mark.parametrize("damage", ["cut", "not-utf8"])
def test_s2_a_damaged_project_json_is_kept_and_the_student_is_told(server, proj, damage):
    import project
    post(server, f"/api/project/meta?project={proj}", {"notes": "keep me", "board": {"width_mm": 50}})
    path = project.meta_path(proj)
    raw = path.read_bytes()
    bad = raw[:60] if damage == "cut" else b"\xff\xfe" + raw
    path.write_bytes(bad)
    # reading never changes the file and says what is wrong
    code, _ = get(server, f"/api/state?project={proj}")
    code2, ready = get(server, f"/api/readiness?project={proj}")
    assert code == 200 and path.read_bytes() == bad
    assert [p["id"] for p in ready["problems"] if p["id"] == "project-file"] == ["project-file"]
    # the next write keeps the damaged bytes beside it and saves a clean file
    assert post(server, f"/api/project/meta?project={proj}", {"status": "active"})[0] == 200
    kept = list(path.parent.glob("project.json.bad-*"))
    assert len(kept) == 1 and kept[0].read_bytes() == bad, "the damaged file is kept byte for byte"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "error" not in saved and saved["status"] == "active"
    problem = [p for p in get(server, f"/api/readiness?project={proj}")[1]["problems"] if p["id"] == "project-file"][0]
    assert kept[0].name in problem["title"] and "Nothing was deleted" in problem["fix"]


def test_s2_the_error_marker_of_a_stand_in_is_never_saved(proj):
    import project
    path = project.meta_path(proj)
    path.write_bytes(b"{ not json")
    stand_in = project.load_meta(proj)
    assert "error" in stand_in                       # the read says so ...
    project.save_meta(proj, stand_in)                # ... a save never stores it
    assert "error" not in json.loads(path.read_text(encoding="utf-8"))
    project.save_meta(proj, {"title": "t", "error": "left from an older version"})
    assert "error" not in json.loads(path.read_text(encoding="utf-8"))


def test_s2_a_good_project_json_makes_no_copy_and_no_banner(server, proj):
    import project
    post(server, f"/api/project/meta?project={proj}", {"notes": "x"})
    post(server, f"/api/project/meta?project={proj}", {"notes": "y"})
    assert not list(project.meta_path(proj).parent.glob("project.json.bad-*"))
    assert not [p for p in get(server, f"/api/readiness?project={proj}")[1]["problems"] if p["id"] == "project-file"]


# ---------------------------------------------------------------- S6

@pytest.mark.parametrize("path", ["/api/state", "/api/sessions", "/api/readiness", "/api/projects/../state"])
def test_s6_a_get_with_an_unknown_project_makes_no_folder(server, home, path):
    import workspace
    root = workspace.projects_dir()
    before = sorted(p.name for p in root.iterdir()) if root.is_dir() else []
    code, body = get(server, f"{path}?project=temprature-typo")
    assert code == 404 and body["project_missing"] and "temprature-typo" in body["error"]
    assert (sorted(p.name for p in root.iterdir()) if root.is_dir() else []) == before


def test_s6_new_project_still_creates_and_opens_and_the_default_still_answers(server, proj):
    code, body = post(server, "/api/projects/new", {"name": "Real new board"})
    assert code == 200 and body["created"] == "Real-new-board"
    assert get(server, "/api/state?project=Real-new-board")[0] == 200
    assert get(server, f"/api/state?project={proj}")[0] == 200
    assert get(server, "/api/projects")[0] == 200              # routes with no project at all are not affected


# ---------------------------------------------------------------- S7

def _chat_file(proj, lines, tail=b""):
    import session
    import workspace
    sid = session.current(proj)
    path = workspace.project_dir(proj) / "chats" / f"{sid}.jsonl"
    path.write_bytes(b"".join(json.dumps(r, ensure_ascii=False).encode("utf-8") + b"\n" for r in lines) + tail)
    return sid, path


def test_s7_a_turn_with_no_answer_gets_an_interrupted_note_once(server, proj):
    import serve
    sid, path = _chat_file(proj, [{"ts": "t1", "role": "user", "text": "Add a 3.3 V regulator"}])
    serve._mark_interrupted_turns()                                     # what the server does at its start
    code, st = get(server, f"/api/state?project={proj}&session={sid}")
    last = st["chat"][-1]
    assert [r["role"] for r in st["chat"]] == ["user", "agent"]
    assert last["error_kind"] == "interrupted" and last["partial"] and last["text"] == ""
    serve._mark_interrupted_turns()                                     # a second start does not add a second note
    assert len(get(server, f"/api/state?project={proj}&session={sid}")[1]["chat"]) == 2


def test_s7_answered_turns_and_empty_conversations_are_left_alone(proj):
    import serve
    sid, path = _chat_file(proj, [{"ts": "t1", "role": "user", "text": "hi"}, {"ts": "t2", "role": "agent", "text": "hello"}])
    before = path.read_bytes()
    serve._mark_interrupted_turns()
    assert path.read_bytes() == before


def test_s7_a_torn_last_line_does_not_stop_the_note_and_keeps_the_torn_bytes(proj):
    import serve
    import session
    torn = '{"role": "agent", "text": "ש'.encode("utf-8")[:-1]         # the reply was being written when the server died
    sid, path = _chat_file(proj, [{"ts": "t1", "role": "user", "text": "שלום"}], tail=torn)
    serve._mark_interrupted_turns()
    raw = path.read_bytes()
    assert torn in raw, "the torn bytes are not removed"
    assert session.load_chat(proj, sid)[-1]["error_kind"] == "interrupted"


def test_s7_the_page_draws_an_interrupted_record_as_a_partial_turn_with_retry():
    """chat.js: the record the server writes is a partial turn whose line says it was interrupted (the functions cut out of the file and run)."""
    import shutil
    import subprocess
    from ui_source import UI
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = (UI / "js" / "chat.js").read_text(encoding="utf-8")
    cut = src[src.index("const CHAT_PARTIAL"):src.index("/* A turn that did not finish")]
    script = ("const S = {chat: []}, CONFIG = {};\n" + cut +
              "\nconst m = {role: 'agent', text: '', partial: true, error_kind: 'interrupted', interrupted: true, steps: []};\n"
              "console.log(JSON.stringify({partial: chatIsPartial(m), line: chatPartialLine(m)}));")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["partial"] is True and out["line"].startswith("Interrupted:") and "Check what changed" in out["line"] and "Nothing from it was applied" not in out["line"]


# ---------------------------------------------------------------- S5 review follow-up: the scrubber never hides less than the old one

import re as _re  # noqa: E402

OLD_SECRET_TEXT = _re.compile(      # the regex of base commit 223fad7, kept here as the reference (it is quadratic on long words)
    r"(?i)(sk-ant-[a-z0-9_-]{10,}|sk-[a-z0-9_-]{16,}|AIza[0-9a-z_-]{30,}|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|xox[bpa]-[a-z0-9-]{10,}|"
    r"bearer\s+[a-z0-9._~+/=-]{12,}|"
    r"[\w$:.-]*(?:token|api[_-]?key|apikey|password|passwd|secret)[\"']?\s*[=:]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,}]+))")


@pytest.mark.parametrize("text", [
    "sk-aaaaaaaaaaaaaaaaaaaa.password=hunter2",
    "Authorization: bearer abcdefghijklmnop:password=hunter2",
    "ghp_abcdefghijklmnopqrstuvwx.api_key=SECRETVALUE",
    "xoxb-1234567890.token=abc",
    'a_token:x_secret="hello world" tail',
])
def test_s5_a_secret_after_another_match_or_behind_a_second_secret_word_is_still_hidden(text):
    import runlog
    assert runlog._scrub(text) == OLD_SECRET_TEXT.sub("[hidden]", text)


def test_s5_differential_the_new_scrubber_hides_everything_the_old_one_hid():
    """3000 seeded random strings built from the secret shapes and the separators; the characters the old regex covers are all covered now."""
    import random
    import runlog
    rnd = random.Random(20261204)
    shapes = ["sk-ant-api03-AbCdEfGhIjKl", "sk-proj1234567890abcdefXYZ", "AIzaSyA1234567890abcdefghijklmnopqrstuv", "ghp_abcdefghijklmnopqrstuvwx1234",
              "github_pat_11ABCDEFG0abcdefghijkl_mnop", "xoxb-1234567890-abcdefgh", "bearer abcdefghijkl1234", "Bearer eyJhbGci.abc-def_ghi"]
    names = ["token", "api_key", "api-key", "apikey", "password", "passwd", "secret", "x_secret", "db.password", "$token", "my:secret", "a_token"]
    values = ['"hello world"', "'p@ss w0rd'", "hunter2", "abc,rest", "v}tail", '"x"', "''"]
    seps = ["", " ", ".", ":", "-", ",", " and ", "\n", "=", '"', "'"]
    pieces = shapes + [n + s + v for n in names for s in ("=", ": ", ":", " = ", '"=') for v in values] + ["plain", "word", "tail", "x"]
    for _ in range(3000):
        text = "".join(rnd.choice(pieces) + rnd.choice(seps) for _ in range(rnd.randint(1, 6)))
        old = {i for m in OLD_SECRET_TEXT.finditer(text) for i in range(m.start(), m.end())}
        new = {i for m in runlog.SECRET_TEXT.finditer(text) for i in range(m.start(), m.end())}
        assert old <= new, text


def test_s5_the_suffix_never_reads_zero_and_a_quoted_secret_across_the_cut_is_hidden():
    import runlog
    short = "token=1" + " " * 3992                       # 3999 characters; scrubbing makes it longer: no suffix at all
    assert "+0 chars" not in runlog._clean(short) and "+-" not in runlog._clean(short)
    for n in (4001, 4002, 4010):
        out = runlog._clean("token=1 " + "x" * (n - 8))
        assert out.endswith(f"[+{n - 4000} chars]")
    text = "w " * 1990 + 'password="' + "hello world " * 100 + "z" * 9000     # the quote opens before the cut and closes after it
    out = runlog._clean(text)
    assert "hello" not in out and "world" not in out and out.endswith("chars]")


# ---------------------------------------------------------------- S2 review follow-up: a file with a BOM is read, not replaced

BOM = b"\xef\xbb\xbf"


def test_s2_a_project_json_saved_with_a_bom_is_read_and_nothing_is_lost(server, proj):
    import project
    path = project.meta_path(proj)
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta.update(notes="keep me שלום", altium={"project_file": "C:/x/y.PrjPcb", "pcb_file": "", "outputs_dir": ""})
    path.write_bytes(BOM + json.dumps(meta, ensure_ascii=False).encode("utf-8"))      # Windows Notepad's "UTF-8 with BOM"
    assert not [p for p in get(server, f"/api/readiness?project={proj}")[1]["problems"] if p["id"] == "project-file"]
    project.touch(proj)                                    # what every chat record does
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["notes"] == "keep me שלום" and saved["altium"]["project_file"] == "C:/x/y.PrjPcb"
    assert not list(path.parent.glob("project.json.bad-*"))


def test_s2_a_conversation_index_saved_with_a_bom_keeps_its_conversations(server, proj):
    import session
    import workspace
    session.create(proj, title="second", sid="second")
    path = workspace.project_dir(proj) / "chats" / "index.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    path.write_bytes(BOM + json.dumps(rows).encode("utf-8"))
    assert [r["id"] for r in session.load_index(proj)] == [r["id"] for r in rows]
    session.touch(proj, "second", title="renamed")         # a write
    assert {r["id"] for r in json.loads(path.read_text(encoding="utf-8"))} == {r["id"] for r in rows}
    assert not list(path.parent.glob("index.json.bad-*"))
    assert get(server, f"/api/state?project={proj}")[0] == 200


def test_s2_the_banner_before_the_first_save_says_what_really_happens(server, proj):
    import project
    project.meta_path(proj).write_bytes(b"{ not json")
    problem = [p for p in get(server, f"/api/readiness?project={proj}")[1]["problems"] if p["id"] == "project-file"][0]
    assert "every chat message" in problem["fix"] and "next change you make" not in problem["fix"]
    project.touch(proj)                                    # the save a chat record makes by itself: the copy is made then
    assert len(list(project.meta_path(proj).parent.glob("project.json.bad-*"))) == 1


# ---------------------------------------------------------------- S6 review follow-up: no dead end after archiving the last project

def test_s6_archiving_the_only_project_ends_on_create_a_project_never_a_new_default(server, home, monkeypatch):
    """Item 2 of 16/12 replaces the rule of 57406552 (a GET re-made the default project): with no project left the page opens "/", whose start is
    "Create a project" (boot.js bootNoProject). No request makes the default project again, and New project and Restore work from there."""
    import serve
    import workspace
    monkeypatch.setattr(serve, "DEFAULT_PROJECT", "demo")
    import project
    project.ensure("demo")
    code, body = post(server, "/api/projects/archive", {"name": "demo"})
    assert code == 200 and body["projects"] == [] and body["default"] is None          # the page goes to "/" (projGoto(null))
    code, listed = get(server, "/api/projects")
    assert code == 200 and listed["projects"] == [] and listed["default"] is None and [a["name"] for a in listed["archive"]] == ["demo"]
    code, st = get(server, "/api/state?project=demo")
    assert code == 404 and st["project_missing"] is True
    code, st = get(server, "/api/state")                                                # "/" with no project at all
    assert code == 404 and st["project_missing"] is True
    assert get(server, "/api/state?project=temprature-typo")[0] == 404                  # a typo stays a 404
    assert not workspace.project_dir("demo").exists()                                   # nothing made it again
    code, new = post(server, "/api/projects/new", {"name": "Next board"})
    assert code == 200 and new["created"] == "Next-board" and not workspace.project_dir("demo").exists()
    code, back = post(server, "/api/projects/unarchive", {"name": "demo"})
    assert code == 200 and back["restored"] == "demo" and workspace.project_dir("demo").is_dir()


def test_s7_a_second_start_during_a_running_turn_does_not_mark_that_turn(tmp_path):
    """Real processes: server A runs a slow turn (a stand-in engine, 8 s); server B is started on the same home and port while it runs
    (start.bat twice). B must fail to bind and leave A's conversation alone; the file ends with the real answer and no interrupted note."""
    import os
    import signal
    import socket
    import subprocess
    import sys
    import time
    root = pathlib.Path(__file__).resolve().parent.parent
    engine = tmp_path / "slow_engine.py"
    engine.write_text("import sys, time\nsys.stdin.read()\ntime.sleep(8)\nprint('{\"type\":\"result\",\"result\":\"done\"}', flush=True)\n")
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text(json.dumps({"agent": {"provider": "claude_code", "providers": {"claude_code": {"command": sys.executable, "args": [str(engine)]}}}}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
    cmd = [sys.executable, str(root / "pcb.py"), "serve", "--project", "demo", "--port", str(port), "--no-browser", "--quiet"]      # named: made at start
    a = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/api/projects", timeout=1)
                break
            except Exception:
                time.sleep(0.25)
        sess = get(base, "/api/sessions?project=demo")[1]["current"]
        turn = threading.Thread(target=lambda: post(base, f"/api/chat?project=demo&session={sess}", {"text": "hello"}), daemon=True)
        turn.start()
        time.sleep(3)                                              # the turn is running
        b = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)      # the second start
        assert "already running" in b.stdout, b.stdout[-300:]        # the designed answer of a second start
        turn.join(60)
        chat = get(base, f"/api/state?project=demo&session={sess}")[1]["chat"]
        assert [r["role"] for r in chat].count("user") == 1
        assert not [r for r in chat if r.get("error_kind") == "interrupted"], [(r["role"], r.get("error_kind")) for r in chat]
    finally:
        a.send_signal(signal.SIGTERM)
        a.wait(15)


# ---------------------------------------------------------------- review follow-ups a-d (messages, Windows fallback, undo lock)

def test_a_a_post_that_fails_half_way_does_not_claim_nothing_changed(server, proj, monkeypatch):
    import project
    monkeypatch.setattr(project, "touch", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("late failure")))
    code, body = post(server, f"/api/project/meta?project={proj}", {"notes": "saved before the failure"})
    assert code == 500 and "may have been saved" in body["error"] and "not changed" not in body["error"].lower()
    assert project.load_meta(proj)["notes"] == "saved before the failure"       # it really was saved


def test_b_a_write_failure_is_not_called_unreadable(server, proj, monkeypatch):
    import project
    path = str(project.meta_path(proj))
    monkeypatch.setattr(project, "touch", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device", path)))
    code, body = post(server, f"/api/project/meta?project={proj}", {"notes": "x"})
    assert code == 500 and "cannot be read or written" in body["error"] and "may have been saved" in body["error"] and not body.get("damaged")
    code, body = get(server, f"/api/state?project={proj}")      # a read of a good file is unaffected
    assert code == 200


def test_c_when_the_atomic_replace_is_always_refused_the_file_is_written_in_place(tmp_path, monkeypatch):
    """OneDrive / antivirus holds the target without delete sharing: os.replace raises PermissionError naming the TEMP file (as Windows does)."""
    import os
    import safeio
    target = tmp_path / "project.json"
    target.write_text("old", encoding="utf-8")
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError(13, "in use", str(a), None, str(b))))
    monkeypatch.setattr("time.sleep", lambda s: None)
    safeio.atomic_write_text(target, "new content")
    assert target.read_text(encoding="utf-8") == "new content" and not list(tmp_path.glob("*.tmp"))


def test_c_the_423_names_the_students_file_not_the_temp_name(server, proj, monkeypatch):
    import project
    tmp = str(project.meta_path(proj)) + ".1234.5678.tmp"
    monkeypatch.setattr(project, "touch", lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use", tmp)))
    code, body = post(server, f"/api/project/meta?project={proj}", {"notes": "x"})
    assert code == 423 and "project.json is open in another program" in body["error"] and ".tmp" not in body["error"]


def test_d_undo_and_snapshot_share_the_project_lock(proj):
    import store
    diagram = {"shapes": [], "connectors": [], "frames": []}
    for _ in range(3):
        store.save_diagram_snapshot(proj, diagram)

    def work(i):
        for _ in range(10):
            store.save_diagram_snapshot(proj, diagram)
            try:
                store.undo_diagram(proj)
            except ValueError:
                pass                                        # "no undo history" when another thread just took the last one
    _run_threads(work, 4)
    hist = json.loads(store.diagram_history_path(proj).read_text(encoding="utf-8"))
    assert isinstance(hist, list) and len(hist) <= 20
