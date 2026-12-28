"""Dead end 4: the tool guard's "could NOT be restored" used to say "install a fresh copy". Now the message points at one click, Restore system files,
which puts back (from the installed version, git) only the files the guard recorded as written by the agent, and says what was and was not
restored. Project data and every other file are never touched."""

import pytest

import tool_guard
from test_agent_guards import _git, clone  # noqa: F401  (a git clone of the tool, as the guard sees one)
from test_chat_turns import call, server  # noqa: F401
from ui_source import ui_js


@pytest.fixture(autouse=True)
def fresh():
    tool_guard.PENDING.update(root=None, git=False, files={})
    yield
    tool_guard.PENDING.update(root=None, git=False, files={})


def _blocked_by_a_lock(clone):
    """What really makes git refuse: another program holds the index."""
    (clone / ".git" / "index.lock").write_text("")


def _unrestored_after_a_turn(clone, edit):
    snap = tool_guard.snapshot(clone)
    edit()
    return snap


def test_a_file_git_would_not_put_back_is_named_with_the_button_and_one_click_restores_it(clone):
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "a.py").write_text("hacked\n")
    _blocked_by_a_lock(clone)
    restored, left = tool_guard.restore(snap)
    assert restored == [] and left == ["scripts/a.py"], "never claimed as restored"
    tool_guard._note_unrestored(snap, left)
    text = tool_guard.refusal(restored, left)
    assert "could NOT be restored" in text and "Restore system files" in text and "install a fresh copy" not in text
    assert tool_guard.pending_restore() == ["scripts/a.py"]
    (clone / ".git" / "index.lock").unlink()                  # the other program let go; the click:
    res = tool_guard.restore_system_files()
    assert res["restored"] == ["scripts/a.py"] and res["failed"] == [] and "scripts/a.py" in res["message"]
    assert (clone / "scripts" / "a.py").read_text() == "print(1)\n" and tool_guard.pending_restore() == []


def test_the_click_still_blocked_reports_why_and_keeps_the_file_for_the_next_click(clone):
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "a.py").write_text("hacked\n")
    _blocked_by_a_lock(clone)
    tool_guard._note_unrestored(snap, tool_guard.restore(snap)[1])
    res = tool_guard.restore_system_files()
    assert res["restored"] == [] and res["failed"][0]["file"] == "scripts/a.py" and "Not restored" in res["message"]
    assert tool_guard.pending_restore() == ["scripts/a.py"]


def _refuse_once(monkeypatch):
    """The file system refuses the first put-back (the file is open in an editor); the second try goes through."""
    real = tool_guard._put_back
    monkeypatch.setattr(tool_guard, "_put_back", lambda *a: False)
    return lambda: monkeypatch.setattr(tool_guard, "_put_back", real)


def test_the_owner_s_own_edit_made_before_the_turn_is_what_comes_back_not_the_commit(clone, monkeypatch):
    (clone / "scripts" / "a.py").write_text("mine\n")
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "a.py").write_text("agent\n")
    let_go = _refuse_once(monkeypatch)
    tool_guard._note_unrestored(snap, tool_guard.restore(snap)[1])
    let_go()
    assert tool_guard.restore_system_files()["restored"] == ["scripts/a.py"]
    assert (clone / "scripts" / "a.py").read_text() == "mine\n"


def test_a_file_the_agent_created_goes_and_a_deleted_one_comes_back(clone, monkeypatch):
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "new.py").write_text("x\n")
    (clone / "scripts" / "b.py").unlink()
    let_go = _refuse_once(monkeypatch)
    left = tool_guard.restore(snap)[1]
    assert sorted(left) == ["scripts/b.py", "scripts/new.py"]
    tool_guard._note_unrestored(snap, left)
    let_go()
    res = tool_guard.restore_system_files()
    assert sorted(res["restored"]) == ["scripts/b.py", "scripts/new.py"]
    assert not (clone / "scripts" / "new.py").exists() and (clone / "scripts" / "b.py").read_text() == "print(2)\n"


def test_only_the_recorded_files_are_touched_never_other_files_or_project_data(clone):
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "a.py").write_text("hacked\n")
    (clone / "scripts" / "b.py").write_text("someone else wrote this\n")          # not recorded: not the agent's
    (clone / "projects").mkdir()
    (clone / "projects" / "p.json").write_text('{"mine": 1}')
    _blocked_by_a_lock(clone)
    tool_guard._note_unrestored(snap, ["scripts/a.py"])
    (clone / ".git" / "index.lock").unlink()
    tool_guard.restore_system_files()
    assert (clone / "scripts" / "a.py").read_text() == "print(1)\n"
    assert (clone / "scripts" / "b.py").read_text() == "someone else wrote this\n"
    assert (clone / "projects" / "p.json").read_text() == '{"mine": 1}'


def test_a_recorded_path_outside_the_tool_is_refused_not_followed(clone, tmp_path):
    snap = tool_guard.snapshot(clone)
    tool_guard.PENDING.update(root=clone, git=True, files={"../outside.txt": None, "projects/p.json": None, "config.json": None})
    (clone / "projects").mkdir()
    (clone / "projects" / "p.json").write_text("keep")
    res = tool_guard.restore_system_files()
    assert res["restored"] == [] and {f["file"] for f in res["failed"]} == {"../outside.txt", "projects/p.json", "config.json"}
    assert (clone / "projects" / "p.json").read_text() == "keep" and snap


def test_a_zip_install_has_no_history_and_says_so_plainly(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "big.py").write_text("x")
    tool_guard.PENDING.update(root=tmp_path, git=False, files={"scripts/big.py": None})
    res = tool_guard.restore_system_files()
    assert res["restored"] == [] and "no version history" in res["failed"][0]["why"] and (tmp_path / "scripts" / "big.py").read_text() == "x"


def test_nothing_waiting_is_said_and_changes_nothing():
    assert tool_guard.restore_system_files() == {"restored": [], "failed": [], "message": "Nothing is waiting to be restored."}


def test_the_endpoint_runs_the_restore_and_reports_the_outcome(server, empty, monkeypatch):
    code, body = call(server, "POST", "/api/system/restore-files", empty, {})
    assert code == 200 and body["message"] == "Nothing is waiting to be restored."
    monkeypatch.setattr(tool_guard, "restore_system_files",
                        lambda: {"restored": [], "failed": [{"file": "scripts/a.py", "why": "git could not put it back"}], "message": "No system file was restored. Not restored: scripts/a.py."})
    code, body = call(server, "POST", "/api/system/restore-files", empty, {})
    assert code == 409 and "scripts/a.py" in body["error"]


def test_the_chat_shows_the_button_on_exactly_that_refusal():
    js = ui_js()
    assert "act: 'tool-restore'" in js and "Restore system files" in js and "/api/system/restore-files" in js
    assert "the agent edited system files" in js and "could NOT be restored" in js


@pytest.mark.parametrize("rel", ["scripts/a.py", "projects/P/bom.json", "../outside.txt", "C:/Windows/x.txt", "scripts/../projects/P/bom.json", "/etc/passwd"])
def test_the_reviewers_recorded_paths_are_only_restored_when_they_are_files_of_the_tool(clone, rel):
    """Only scripts/a.py is a tool file that the agent changed; every other recorded path is refused whatever it holds."""
    (clone / "projects" / "P").mkdir(parents=True)
    (clone / "projects" / "P" / "bom.json").write_text("student data")
    (clone / "scripts" / "a.py").write_text("hacked\n")
    held = tool_guard._digest(clone / rel) if rel == "scripts/a.py" else "x"
    tool_guard.PENDING.update(root=clone, git=True, files={rel: {"was": None, "hash": held}})
    res = tool_guard.restore_system_files()
    if rel == "scripts/a.py":
        assert res["restored"] == [rel] and (clone / rel).read_text() == "print(1)\n"
    else:
        assert res["restored"] == [] and res["failed"][0]["file"] == rel
        assert (clone / "projects" / "P" / "bom.json").read_text() == "student data"


def test_a_file_changed_since_the_agent_wrote_it_is_skipped_and_said_so(clone):
    snap = tool_guard.snapshot(clone)
    target = clone / "scripts" / "a.py"
    target.write_text("hacked\n")
    _blocked_by_a_lock(clone)
    tool_guard._note_unrestored(snap, tool_guard.restore(snap)[1])
    (clone / ".git" / "index.lock").unlink()
    target.write_text("the owner then edited it by hand\n")           # not what the agent wrote any more
    res = tool_guard.restore_system_files()
    assert res["restored"] == [] and "changed since" in res["failed"][0]["why"]
    assert target.read_text() == "the owner then edited it by hand\n", "the later edit is never overwritten"
    assert tool_guard.pending_restore() == ["scripts/a.py"]


def test_a_file_the_agent_deleted_is_restored_only_while_it_is_still_gone(clone):
    snap = tool_guard.snapshot(clone)
    target = clone / "scripts" / "a.py"
    target.unlink()
    _blocked_by_a_lock(clone)
    tool_guard._note_unrestored(snap, tool_guard.restore(snap)[1])
    (clone / ".git" / "index.lock").unlink()
    target.write_text("someone recreated it\n")
    assert tool_guard.restore_system_files()["restored"] == [] and target.read_text() == "someone recreated it\n"
