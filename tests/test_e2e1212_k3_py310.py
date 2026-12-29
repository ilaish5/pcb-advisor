"""Batch K round 3: scripts/ must parse on Python 3.10 (no backslash inside an f-string's braces), and an action without a run line never holds."""
import ast
import pathlib
import sys
import threading

import pytest

import serve
from altium import bridge

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
FILES = sorted(p for p in SCRIPTS.rglob("*.py") if ".venv" not in p.parts)


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(SCRIPTS)))
def test_k3_every_script_parses_as_python_310(path):
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(SCRIPTS)))
def test_k3_no_backslash_inside_fstring_braces(path):
    """3.12 accepts it (PEP 701), 3.10 / 3.11 raise SyntaxError, and feature_version does not flag it: look at every {expression} itself."""
    src = path.read_text(encoding="utf-8")
    bad = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FormattedValue):
            seg = ast.get_source_segment(src, node.value) or ""
            if "\\" in seg:
                bad.append(f"line {node.lineno}: {seg[:60]}")
    assert not bad, bad


def test_k3_the_check_catches_a_backslash(tmp_path):
    src = "x = f\"{re.split(r'[\\\\/]', y)[-1]}\"\n"
    if sys.version_info < (3, 12):          # the parser itself refuses it there, so the first test above catches it
        with pytest.raises(SyntaxError, match="backslash"):
            ast.parse(src)
        return
    tree = ast.parse(src)
    found = [n for n in ast.walk(tree) if isinstance(n, ast.FormattedValue) and "\\" in (ast.get_source_segment(src, n.value) or "")]
    assert found


# ---- resize_outline: no run line, so no hold
def test_k3_gated_without_hold_runs_bare_and_never_waits(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("waited for a window")
    monkeypatch.setattr(serve, "_modal_wait", boom)
    monkeypatch.setattr(bridge, "modal_now", lambda: bridge.SIGN_IN_OPEN)
    assert serve._gated("p", bridge, "altium.resize_outline", lambda: 7, hold=False) == 7


def test_k3_resize_with_sign_in_open_refuses_at_once_and_frees_the_lock(monkeypatch):
    monkeypatch.setattr(bridge, "modal_now", lambda: bridge.SIGN_IN_OPEN)

    def refuse(*a, **k):
        raise bridge.BridgeError(bridge.SIGN_IN_OPEN)          # what check_no_modal says before anything is launched
    monkeypatch.setattr(bridge, "resize_outline", refuse)
    assert serve.STEP_LOCK.acquire(blocking=False)
    try:
        out = {}

        def run():
            try:
                serve._gated("p", bridge, "altium.resize_outline", lambda: bridge.resize_outline("p", 1, 1), hold=False)
            except bridge.BridgeError as exc:
                out["said"] = str(exc)
        t = threading.Thread(target=run)
        t.start()
        t.join(3)
        assert not t.is_alive(), "the request hung on the window"
        assert out["said"] == bridge.SIGN_IN_OPEN
    finally:
        serve.STEP_LOCK.release()
    assert serve.STEP_LOCK.acquire(blocking=False)
    serve.STEP_LOCK.release()


def test_k3_the_resize_route_passes_hold_false():
    src = (SCRIPTS / "serve.py").read_text(encoding="utf-8")
    i = src.index('_gated(proj, bridge, "altium.resize_outline"')       # the call itself (the name is also a step label now)
    assert "hold=False" in src[i:i + 400]
