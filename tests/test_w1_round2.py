"""W1 round 2: a shell call owns a path only when it clearly writes it; with no call record nothing is reverted."""
import hashlib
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
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "kept.md").write_text("old\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "x")
    return tmp_path


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def B(cmd, tool="Bash"):
    return [{"tool": tool, "label": "x", "input": {"command": cmd}}]


@pytest.mark.parametrize("calls", [
    B("cat docs/kept.md"), B("grep -n foo kept.md 2>/dev/null"), B("git log -1 -- docs/kept.md"), B("ls docs | grep kept.md > /dev/null"),
    B("Get-Content docs/kept.md | Out-Null", "PowerShell"), [{"tool": "Read", "label": "r", "input": {"file_path": "docs/kept.md"}}],
    B("python -c \"import json;t=open('docs/kept.md').read();json.dump({},open('/tmp/o','w'))\""),
    [{"tool": "Write", "label": "w", "input": {"file_path": "C:/somewhere/else/kept.md"}}]])
def test_read_only_calls_never_own_a_changed_file(clone, calls):
    snap = tool_guard.snapshot(clone)
    f = clone / "docs" / "kept.md"
    f.write_text("FOREIGN WRITE\n")
    h = _sha(f)
    foreign = []
    assert tool_guard.restore(snap, calls, foreign) == ([], [])
    assert foreign == ["docs/kept.md"] and _sha(f) == h


@pytest.mark.parametrize("cmd,tool", [
    ("echo x > docs/kept.md", "Bash"), ("echo x >> docs/kept.md", "Bash"), ("rm docs/kept.md", "Bash"), ("sed -i s/a/b/ docs/kept.md", "Bash"),
    ("cp /tmp/x docs/kept.md", "Bash"), ("git checkout -- docs/kept.md", "Bash"), ("echo x | tee docs/kept.md", "Bash"),
    ("Set-Content docs/kept.md 'x'", "PowerShell"), ("'x' | Out-File docs/kept.md", "PowerShell")])
def test_a_clearly_writing_command_owns_its_target(clone, cmd, tool):
    snap = tool_guard.snapshot(clone)
    (clone / "docs" / "kept.md").write_text("changed\n")
    foreign = []
    assert tool_guard.restore(snap, B(cmd, tool), foreign) == (["docs/kept.md"], []) and foreign == []


def test_a_change_no_call_accounts_for_is_writer_unknown_never_another_program():
    msg = tool_guard.refusal([], [], ["docs/x.md"])
    assert "another program" not in msg and "Other files changed while the agent worked" in msg and "nobody is blamed" not in msg


def test_no_record_reverts_nothing_even_a_tracked_code_file(clone):
    (clone / "a.py").write_text("print(1)\n")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-qm", "a")
    snap = tool_guard.snapshot(clone)
    (clone / "a.py").write_text("hacked\n")
    foreign = []
    assert tool_guard.restore(snap, tool_guard.UNKNOWN, foreign) == ([], [])
    assert (clone / "a.py").read_text() == "hacked\n" and snap["unknown"] == ["a.py"]
