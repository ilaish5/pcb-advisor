"""UX C20: the not-linked banner shows only on stages that work with Altium (or after an Altium action fails), never on Idea, BOM or Settings; no Open Settings button on Settings."""
import json
import re
import subprocess

from test_wave4_verify_fixes import _node_bin
from ui_source import UI

READY = (UI / "js" / "ready.js").read_text(encoding="utf-8")


def _run(main, side, problem, tried=False):
    ids = re.search(r"const READY_LINK_VIEWS = .*?;", READY).group(0)
    alt = re.search(r"const READY_ALTIUM_IDS = .*?;", READY).group(0)
    nov = re.search(r"const readyNoLinkViews = .*?;", READY).group(0)
    fn = re.search(r"const readyOnView = p => \{.*?\n\};\n", READY, re.S).group(0)
    code = (f"const mainView=()=>{json.dumps(main)}, sideView=()=>{json.dumps(side)};\nlet readyTried={json.dumps(tried)};\n"
            f"{alt}\n{ids}\n{nov}\n{fn}\nconsole.log(JSON.stringify(readyOnView({json.dumps(problem)})));")
    return json.loads(subprocess.run([_node_bin(), "-e", code], capture_output=True, text=True, check=True).stdout)


def test_link_banner_views():
    L = {"id": "link"}
    assert _run("settings", "", L) is False
    assert _run("idea", "", L) is False
    assert _run("bom", "", L) is False
    for v in ("sch", "pcb", "rules", "outputs", "checks"):
        assert _run(v, "", L) is True
    assert _run("bom", "pcb", L) is True
    assert _run("settings", "", {"id": "altium"}) is True


def test_link_banner_after_altium_action_tried():
    L = {"id": "link"}
    assert _run("skills", "", L) is False
    assert _run("skills", "", L, tried=True) is True
    for v in ("idea", "bom", "settings"):
        assert _run(v, "", L, tried=True) is False
    core = (UI / "js" / "core.js").read_text(encoding="utf-8")
    assert "readyTried = true" in core


def test_no_open_settings_button_on_settings():
    assert "p.page === 'settings' && typeof mainView === 'function' && mainView() === 'settings'" in READY
