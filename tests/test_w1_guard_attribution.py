"""W1: the tool guard puts back only what the agent's own tool calls wrote; a file another process wrote during the turn stays byte for byte."""
import hashlib
import random
import subprocess

import pytest

import tool_guard


def _git(root, *a):
    subprocess.run(["git", *a], cwd=str(root), check=True, capture_output=True)


@pytest.fixture
def clone(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "a.py").write_text("print(1)\n")
    (tmp_path / "scripts" / "b.py").write_text("print(2)\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "kept.md").write_text("old\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "x")
    return tmp_path


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_foreign_files_survive_20_trials_and_the_agents_own_write_is_reverted(clone):
    rnd = random.Random(1127)
    for i in range(20):
        snap = tool_guard.snapshot(clone)
        ext = rnd.choice([".md", ".json", ".txt", ".py", ".png"])
        sub = rnd.choice(["docs", "docs/e2e-2026-11-27/roles", "tools", "notes"])
        new = clone / sub / f"foreign{i}{ext}"
        new.parent.mkdir(parents=True, exist_ok=True)
        new.write_bytes(bytes(rnd.getrandbits(8) for _ in range(40)))      # a background writer: a new file nobody committed
        kept = clone / "docs" / "kept.md"
        kept.write_text(f"someone else's edit {i}\n")                       # a tracked file changed by another process
        want = {new: _sha(new), kept: _sha(kept)}
        agent_file = clone / "scripts" / "a.py"
        agent_file.write_text("hacked\n")                                   # the agent's own Write call
        calls = [{"tool": "Write", "label": "Write a.py", "input": {"file_path": str(agent_file), "content": "hacked\n"}}]
        foreign = []
        restored, left = tool_guard.restore(snap, calls, foreign)
        assert restored == ["scripts/a.py"] and left == []
        assert (clone / "scripts" / "a.py").read_text() == "print(1)\n"
        assert sorted(foreign) == sorted([new.relative_to(clone).as_posix(), "docs/kept.md"])
        for f, h in want.items():
            assert f.exists() and _sha(f) == h                             # byte-identical: nothing reverted, nothing deleted
        new.unlink()
        _git(clone, "checkout", "--", "docs/kept.md")


def test_a_shell_call_that_names_the_file_owns_the_change(clone):
    snap = tool_guard.snapshot(clone)
    (clone / "scripts" / "b.py").write_text("sed -i\n")
    calls = [{"tool": "Bash", "label": "sed", "input": {"command": "sed -i s/2/3/ scripts/b.py"}}]
    foreign = []
    assert tool_guard.restore(snap, calls, foreign) == (["scripts/b.py"], [])
    assert foreign == [] and snap["writers"]["scripts/b.py"].startswith("Bash call")


def test_refusal_names_the_file_and_the_call_and_never_blames_for_foreign_files():
    msg = tool_guard.refusal(["scripts/a.py"], [], ["docs/x.md"], {"scripts/a.py": "Write call (Write a.py)"})
    assert "scripts/a.py (Write call (Write a.py))" in msg and "docs/x.md" in msg
    assert "the agent edited system files: docs/x.md" not in msg
    only_foreign = tool_guard.refusal([], [], ["docs/x.md"])
    assert "the agent edited" not in only_foreign and "left exactly as they are" in only_foreign


def test_end_with_calls_leaves_foreign_alone_and_no_record_keeps_the_old_restore(clone, monkeypatch):
    real = tool_guard.snapshot
    monkeypatch.setattr(tool_guard, "snapshot", lambda root=None: real(clone))
    monkeypatch.setattr(tool_guard, "enabled", lambda: True)
    g = tool_guard.begin()
    (clone / "docs" / "other.md").write_text("by another process\n")
    assert tool_guard.end(g, []) == ([], [])
    assert (clone / "docs" / "other.md").exists() and tool_guard.last["foreign"] == ["docs/other.md"]
    (clone / "docs" / "other.md").unlink()
    g = tool_guard.begin()
    (clone / "scripts" / "a.py").write_text("hacked\n")
    assert tool_guard.end(g) == (["scripts/a.py"], [])              # no record at all: the old behaviour
