"""E-#5+#2: ONE "Altium not reachable" state (server) and its plain student words (UI, run in node)."""
import pathlib
import shutil
import subprocess

import pytest

from altium import bridge

JS = pathlib.Path(__file__).resolve().parent / "e2e_js"


def test_every_cause_gives_the_same_reason_and_action():
    for args, state in (((True, [], [], ""), "closed"), ((True, [1], [], ""), "starting"), ((True, [1], ["x"], "a window blocks it"), "modal"),
                        ((False, None, [], ""), "unsupported")):
        r = bridge.classify_reach(*args)
        assert r["state"] == state and r["reachable"] is False
        assert r["reason"] == bridge.REACH_REASON and r["action"] == bridge.REACH_ACTION
    assert bridge.classify_reach(True, [1], ["Altium Designer"], "")["reachable"] is True


def test_platform_words_are_dev_detail_only():
    r = bridge.classify_reach(False, None, [], "")
    assert "Windows" not in r["reason"] + r["action"] and "Windows" in r["detail"]


def test_reach_never_raises_without_altium():
    assert bridge.reach()["reachable"] in (True, False)


def test_ui_plain_words_and_gating():
    if not shutil.which("node"):
        pytest.skip("node is not available")
    r = subprocess.run(["node", str(JS / "altium_reach.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
