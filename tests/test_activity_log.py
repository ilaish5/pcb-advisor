"""
The per-project activity log (scripts/activity.py): one append-only timeline, projects/<p>/activity.jsonl, that every source writes to
(user, agent with each tool call in full, altium batches in full, chat, system), with long fields cut, secrets hidden, nothing ever
pruned, and an export zip (endpoint + the project menu entry).
"""
import io
import json
import zipfile

import pytest

import activity
import runlog
from test_runlog import call, server, logs  # noqa: F401  (fixtures)


def rows(project, source=None, kind=None):
    return [r for r in activity.read(project) if (source is None or r["source"] == source) and (kind is None or r["kind"] == kind)]


def _feed_turn(calls):
    """A Claude Code stream with these (tool, input, result) calls -> the meta the gateway returns."""
    from gateway.claude_code import _Turn
    t = _Turn()
    for i, (tool, inp, result) in enumerate(calls):
        t.feed(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": str(i), "name": tool, "input": inp}]}}))
        t.feed(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": str(i), "content": result}]}}))
    t.feed(json.dumps({"type": "result", "result": "done", "usage": {"input_tokens": 10, "output_tokens": 5}, "total_cost_usd": 0.01}))
    _, meta, _ = t.final()
    return meta


# ---------------------------------------------------------------- every source writes to the timeline

def test_a_record_has_ts_source_kind_and_data(empty):
    rec = activity.add(empty, "system", "note", {"a": 1})
    last = activity.read(empty)[-1]
    assert last == rec and set(last) == {"ts", "source", "kind", "data"} and last["data"] == {"a": 1}
    assert activity.add(empty, "nonsense", "x")["source"] == "system"
    assert activity.add("no-such-project", "user", "x") is None and activity.add("../evil", "user", "x") is None


def test_user_actions_from_the_usage_log_go_to_the_timeline(empty):
    runlog.usage(empty, "click", text="Make BOM", act="bom-make")
    runlog.usage(empty, "message", text="add a buck " * 600, chat="s1")      # longer than the usage log keeps (4000)
    clicks = rows(empty, "user", "click")
    assert clicks and clicks[-1]["data"]["act"] == "bom-make"
    msg = rows(empty, "user", "message")[-1]["data"]["text"]
    assert len(msg) == len("add a buck " * 600) and "[cut" not in msg
    runlog.usage(empty, "answer", text="Done.", ok=True)
    runlog.usage(empty, "step", op="route", phase="end", ok=False)
    assert rows(empty, "agent", "answer") and rows(empty, "system", "step")
    assert (activity.path(empty).parent / "usage-log.jsonl").is_file()        # the old file is still written


def test_chat_lines_go_to_the_timeline(empty):
    import session
    session.append(empty, "s1", {"role": "user", "text": "hello", "ts": "t"})
    session.append(empty, "s1", {"role": "assistant", "text": "hi"})
    got = rows(empty, "chat")
    assert [r["kind"] for r in got[-2:]] == ["user", "assistant"] and got[-2]["data"]["session"] == "s1" and got[-2]["data"]["text"] == "hello"
    assert session.load_chat(empty, "s1")[0]["text"] == "hello"


def test_every_agent_tool_call_is_logged_in_full_with_its_turn(empty):
    import introspect
    long_out = "line\n" * 3000                                                    # 15000 chars: the turns log keeps 1500
    meta = _feed_turn([("Bash", {"command": "python scripts/calc.py buck"}, long_out),
                       ("Read", {"file_path": "/p/bom.json"}, "{}")])
    res = {"provider": "claude_code", "model": "m", "usage": meta}
    introspect.record(empty, "s1", "chat", res, 2.0, reply="ok")
    turn = rows(empty, "agent", "turn")[-1]["data"]
    tools = rows(empty, "agent", "tool")
    assert turn["model"] == "m" and turn["tokens_out"] == 5 and turn["session"] == "s1" and "calls" not in turn
    assert [t["data"]["tool"] for t in tools] == ["Bash", "Read"] and all(t["data"]["turn"] == turn["turn"] for t in tools)
    assert tools[0]["data"]["input"] == {"command": "python scripts/calc.py buck"} and tools[0]["data"]["result"] == long_out
    assert tools[0]["data"]["n"] == 1 and tools[1]["data"]["n"] == 2 and "result_ts" in tools[0]["data"]
    assert len(introspect.turns(empty)[-1]["calls"][0]["result"]) < 2000            # turns-log.jsonl is unchanged


def test_an_engine_without_full_calls_still_logs_its_calls_and_denials(empty):
    import introspect
    res = {"provider": "agy", "model": "g", "usage": {"calls": [{"tool": "run_command", "input": {"cmd": "ls"}, "result": "a"}],
                                                      "denied": [{"tool": "Write", "input": {"file_path": "x"}, "reason": "no"}]}}
    introspect.record(empty, "s2", "chat", res, 1.0)
    assert rows(empty, "agent", "tool")[-1]["data"]["tool"] == "run_command"
    assert rows(empty, "agent", "tool-denied")[-1]["data"]["reason"] == "no"


def test_every_altium_run_is_logged_in_full(empty, logs, monkeypatch):  # noqa: F811
    from altium import bridge
    lines = [f"log line {i}" for i in range(40)]
    monkeypatch.setattr(bridge, "_run_commands", lambda *a, **k: lines)
    long_field = "N" * 500
    with runlog.for_project(empty):
        bridge.run_commands([["PLACE", "U1", "10", "20", long_field]])
    b = rows(empty, "altium", "batch")[-1]["data"]
    assert b["ok"] is True and b["commands"] == ["PLACE"] and b["args"] == [["PLACE", "U1", "10", "20", long_field]]
    assert b["result"] == lines and isinstance(b["seconds"], float)

    def boom(*a, **k):
        raise bridge.BridgeError("dialog: Cannot place")
    monkeypatch.setattr(bridge, "_run_commands", boom)
    with runlog.for_project(empty), pytest.raises(bridge.BridgeError):
        bridge.run_commands([["PLACE", "U2"]])
    b = rows(empty, "altium", "batch")[-1]["data"]
    assert b["ok"] is False and "Cannot place" in b["error"]
    n = len(rows(empty, "altium", "batch"))
    monkeypatch.setattr(bridge, "_run_commands", lambda *a, **k: [])
    bridge.run_commands([["PING"]])                                                # no project: run log only
    assert len(rows(empty, "altium", "batch")) == n


def test_stage_logs_and_server_failures_go_to_the_timeline(empty):
    import store
    store.append(empty, "bom-log.jsonl", {"ts": store.now(), "op": "add", "line": "U1"})
    store.append(empty, "altium-log.jsonl", {"ts": store.now(), "by": "altium-bridge", "op": "place"})
    store.append(empty, "proposals.jsonl", {"ts": store.now(), "id": "p1"})
    assert rows(empty, "system", "bom-log")[-1]["data"]["line"] == "U1"
    assert rows(empty, "altium", "altium-log")[-1]["data"]["op"] == "place"
    assert rows(empty, "system", "proposals")
    runlog.exception("exception", ValueError("bad"), where="step.route", project=empty)
    assert "ValueError: bad" in rows(empty, "system", "exception")[-1]["data"]["error"]
    runlog.event("chat", phase="end", ok=True, project=empty)
    assert rows(empty, "system", "chat")
    runlog.event("start", project=empty)                                           # not every run-log kind: no noise
    assert not rows(empty, "system", "start")


def test_the_timeline_is_chronological(empty):
    import store
    runlog.usage(empty, "click", text="a")
    store.append(empty, "bom-log.jsonl", {"op": "b"})
    runlog.usage(empty, "click", text="c")
    ts = [r["ts"] for r in activity.read(empty)]
    assert ts == sorted(ts)


# ---------------------------------------------------------------- truncation and redaction

def test_long_fields_are_cut_with_a_note():
    v = activity.clean({"result": "x" * 30000, "short": "y" * 100, "items": list(range(700))})
    assert v["result"].startswith("x" * activity.FIELD_MAX) and v["result"].endswith(f"[cut: {30000 - activity.FIELD_MAX} more of 30000 chars]")
    assert v["short"] == "y" * 100
    assert len(v["items"]) == activity.MAX_ITEMS + 1 and v["items"][-1] == "[cut: 200 more items]"
    deep = {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": {"i": "x"}}}}}}}}}
    json.dumps(activity.clean(deep))


@pytest.mark.parametrize("text", [
    "ANTHROPIC_API_KEY=sk-ant-api03-abcdefghijklmnop1234",
    "curl -H 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz123'",
    "GITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    'password: "hunter2hunter2"',
])
def test_secret_text_is_hidden(empty, text):
    meta = _feed_turn([("Bash", {"command": f"echo {text}"}, f"out {text}")])
    import introspect
    introspect.record(empty, "s", "chat", {"provider": "claude_code", "model": "m", "usage": meta}, 1.0)
    raw = activity.path(empty).read_text(encoding="utf-8")
    secret = text.split("=", 1)[-1].split(":", 1)[-1].strip(" '\"").split()[-1].strip("'\"")
    assert secret not in raw and "[hidden]" in raw


def test_secret_named_keys_are_hidden_but_counts_are_kept():
    v = activity.clean({"api_key": "abc", "x-api-key": "abc", "token": "t", "Authorization": "Basic z", "password": "p",
                        "tokens_in": 120, "tokens_out": 7, "monkey": "ok", "headers": {"cookie": "c=1"}, "empty_token": ""})
    for k in ("api_key", "x-api-key", "token", "Authorization", "password"):
        assert v[k] == "[hidden]", k
    assert v["headers"]["cookie"] == "[hidden]"
    assert v["tokens_in"] == 120 and v["tokens_out"] == 7 and v["monkey"] == "ok" and v["empty_token"] == ""


# ---------------------------------------------------------------- never pruned

def test_the_timeline_is_never_rolled_or_pruned(empty, logs, monkeypatch):  # noqa: F811
    import introspect
    old = {"ts": "2020-01-01T00:00:00.000", "source": "user", "kind": "click", "data": {"text": "the very first click"}}
    activity.path(empty).write_text(json.dumps(old) + "\n", encoding="utf-8")
    monkeypatch.setattr(runlog, "USAGE_ROLL", 10)                   # usage-log.jsonl and turns-log.jsonl roll at once...
    monkeypatch.setattr(introspect, "ROLL", 10)
    logs.mkdir(parents=True, exist_ok=True)
    for day in range(1, 30):                                        # ...and the run log keeps only KEEP_DAYS files
        (logs / f"run-2020-01-{day:02d}.jsonl").write_text("{}\n")
    runlog._state["pruned"] = None
    for i in range(50):
        runlog.usage(empty, "click", text=f"c{i}")
        introspect.record(empty, "s", "chat", {"provider": "p", "model": "m", "usage": {}}, 0.1)
        runlog.event("exception", error="e", project=empty)
    got = activity.read(empty)
    assert got[0] == old
    assert len([r for r in got if r["kind"] == "click"]) == 51 and len(rows(empty, "agent", "turn")) == 50
    assert len(list(logs.glob("run-*.jsonl"))) <= runlog.KEEP_DAYS + 1    # the run log was pruned meanwhile (plus today's file)


# ---------------------------------------------------------------- export

def test_home_paths_become_the_generic_user():
    assert activity.user_home(r"C:\Users\Jane Doe\AppData\x") == r"C:\Users\<user>\AppData\x"
    assert activity.user_home(r"d:/Users/bob/Documents") == "C:/Users/<user>/Documents"
    s = json.dumps({"p": r"C:\Users\jane\proj"})
    assert json.loads(activity.user_home(s)) == {"p": r"C:\Users\<user>\proj"}
    assert activity.user_home(r"C:\Users\Public\x") == r"C:\Users\Public\x"


def test_the_export_holds_the_timeline_the_logs_and_the_chats(empty):
    import introspect
    import session
    import store
    runlog.usage(empty, "click", text=r"opened C:\Users\jane\Desktop\board.PcbDoc")
    session.append(empty, "s1", {"role": "user", "text": "hi"})
    introspect.record(empty, "s1", "chat", {"provider": "p", "model": "m", "usage": _feed_turn([("Bash", {"command": "ls"}, "a")])}, 0.1)
    store.append(empty, "bom-log.jsonl", {"op": "add"})
    p = activity.path(empty).parent
    (p / "usage-log.1.jsonl").write_text('{"kind": "view"}\n')
    (p / "Board.PcbDoc").write_bytes(b"binary")
    z = zipfile.ZipFile(io.BytesIO(activity.export_zip(empty)))
    names = set(z.namelist())
    for want in ("README.txt", "activity.jsonl", "logs/usage-log.jsonl", "logs/usage-log.1.jsonl", "logs/turns-log.jsonl",
                 "logs/bom-log.jsonl", "chats/s1.jsonl"):
        assert want in names, want
    assert not any(n.endswith(".PcbDoc") for n in names)
    text = z.read("activity.jsonl").decode()
    assert "jane" not in text and r"C:\\Users\\<user>\\Desktop" in text
    sources = {json.loads(line)["source"] for line in text.splitlines()}
    assert {"user", "agent", "chat", "system"} <= sources
    assert "jane" not in z.read("logs/usage-log.jsonl").decode()
    with pytest.raises(ValueError):
        activity.export_zip("no-such-project")


def test_the_export_endpoint_sends_a_zip_same_origin_only(server, empty):  # noqa: F811
    runlog.usage(empty, "click", text="x")
    code, body = call(server, "GET", f"/api/activity/export?project={empty}", headers={"X-PCB-Report": "1"})
    assert code == 200 and body[:2] == b"PK" and "activity.jsonl" in zipfile.ZipFile(io.BytesIO(body)).namelist()
    assert call(server, "GET", "/api/activity/export?project=nope", headers={"X-PCB-Report": "1"})[0] == 404
    assert call(server, "GET", f"/api/activity/export?project={empty}", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call(server, "GET", f"/api/activity/export?project={empty}", headers={"Origin": "http://evil.example", "X-PCB-Report": "1"})[0] == 403


def test_the_project_menu_has_one_export_entry():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"
    shell = (root / "shell.js").read_text(encoding="utf-8")
    assert shell.count("act: 'activity-export'") == 1
    assert "/api/activity/export" in (root / "views" / "pages.js").read_text(encoding="utf-8")


def test_the_rerun_join_keeps_the_calls_elif_with_its_own_if():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "scripts" / "serve.py").read_text(encoding="utf-8")
    i = src.index('u2["calls"] = u1["calls"] + u2["calls"]')
    nxt = src[i:].split("\n")[1].strip()
    assert nxt.startswith("elif isinstance(u2, dict)"), nxt


def test_a_claude_folder_name_hides_the_users_name_too():
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
    import activity
    import runlog
    t = "projects\\\\C--Users-jdoe-AppData-Local-x and c--Users-Public-Documents"
    for out in (activity.user_home(t), runlog.home_paths(t)):
        assert "jdoe" not in out and "C--Users-<user>-AppData" in out and "c--Users-Public-Documents" in out
