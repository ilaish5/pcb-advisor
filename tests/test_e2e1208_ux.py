"""E2E 2026-12-08, lane F (ux): U01..U13. Static checks of the UI source, node for the Gerber parser, python for the idea-conflict rule."""
import json
import re
import shutil
import subprocess
import sys

import pytest

from ui_source import UI

sys.path.insert(0, str(UI.parent / "scripts"))


def js(name):
    return (UI / "js" / name).read_text(encoding="utf-8")


CHAT, CORE, SHELL, BOOT, KIT = js("chat.js"), js("core.js"), js("shell.js"), js("boot.js"), js("kit.js")


def test_u01_draft_kept_per_conversation_and_never_dropped():
    assert "chatDraftSave" in CHAT and "chatDraftRestore" in CHAT
    assert re.search(r"addEventListener\('input'.*chatDraftSave", CHAT)
    # send() while a turn runs queues the text instead of returning silently
    m = re.search(r"async function send\(text, opts\) \{(.*?)const own", CHAT, re.S)
    assert "chatEnqueue(text)" in m.group(1) and "|| pending) return" not in m.group(1)
    assert "!e.shiftKey" in CHAT                                   # Shift+Enter stays a newline


def test_u02_render_error_keeps_content_and_offers_retry():
    assert "function renderThreadInner" in CHAT
    m = re.search(r"function renderThread\(force\) \{(.*?)\n\}", CHAT, re.S).group(1)
    assert "try {" in m and "catch" in m and "chatRenderFailed(true)" in m
    assert "chat-render-retry" in CHAT and "Retry" in CHAT


def test_u03_one_next_source():
    assert "function nextStepOf" in SHELL
    assert re.search(r"function stageNextBtn.*?", SHELL)
    assert "nextStepOf(here.id)" in CHAT                            # the chat chip reads the same function


def test_u04_clicked_button_is_not_swapped_by_background_render():
    assert "uiHoldBackground" in CORE and "uiHoldBackground()) {" in CORE
    assert "uiActAt = Date.now()" in CORE


def test_u05_long_actions_show_elapsed_time():
    assert "Still working" in CORE and "workStart" in CORE and "workEnd" in CORE
    assert "/^\\/api\\/chat\\b/" in CORE                            # the chat has its own working line


def test_u06_opens_on_last_project():
    assert "LAST_PROJECT_KEY" in BOOT
    assert re.search(r"lsGet\(LAST_PROJECT_KEY\)", BOOT) and "lsSet(LAST_PROJECT_KEY, PROJECT)" in BOOT


def test_u07_new_project_layer_choice_is_visible_and_has_unit():
    assert 'type="radio" name="layers" value="4"' in CORE
    assert "input[name=layers]:checked" in CORE
    assert "in mm" in CORE


def test_u08_guesses_can_be_confirmed_in_one_click_and_are_not_hover_only():
    idea = js("views/idea.js")
    assert "confirm-guesses" in idea and "Confirm all guesses" in idea
    css = (UI / "styles" / "idea.css").read_text(encoding="utf-8")
    assert ".req-row.is-assumed .req-acts{opacity:1}" in css


def test_u09_conflict_resolved_once_any_item_says_how_the_time_is_set():
    import idea_conflicts as c
    clocks = {"topic": "Clocks", "text": "RTC keeps time when unplugged"}
    power = {"topic": "Power", "text": "USB powered only, no battery"}
    fix = {"topic": "RTC backup", "text": "After each plug-in the PC sets the RTC time over USB (CDC)"}
    assert len(c.find([clocks, power])) == 1
    assert c.find([clocks, fix, power]) == []


def test_u10_notices_deduped_by_key_and_label():
    assert "seenN" in KIT and "seenN.has(i)" in KIT


def test_u11_plain_wheel_scrolls_ctrl_wheel_zooms():
    pv = js("views/previews.js")
    assert re.search(r"addEventListener\('wheel', e => \{\s*if \(!\(e\.ctrlKey \|\| e\.metaKey\)\) return;", pv)
    assert "Scroll to zoom" not in pv
    assert "!(e.ctrlKey || e.metaKey)" in (UI / "diagram.js").read_text(encoding="utf-8")


def _node(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_u12_gerber_viewer_draws_lines_flashes_regions_and_says_what_it_skips():
    path = str(UI / "js" / "views" / "gerbview.js")
    gbr = ("%FSLAX24Y24*%\\n%MOMM*%\\n%ADD10C,0.2*%\\n%ADD11R,1.0X0.5*%\\n%ADD12MYMACRO,1*%\\nD10*\\nX0Y0D02*\\nX100000Y0D01*\\n"
           "D11*\\nX50000Y50000D03*\\nD12*\\nX20000Y20000D03*\\nG36*\\nX0Y0D02*\\nX10000Y0D01*\\nX10000Y10000D01*\\nG37*\\nM02*")
    out = _node("globalThis.onAct=()=>{};const g=require(%s);const r=g.gerberSvg('%s');console.log(JSON.stringify({s:r.shapes,u:r.unsupported,w:r.width,svg:r.svg.slice(0,4)}))"
                % (json.dumps(path), gbr))
    assert out["s"] == 4 and abs(out["w"] - 10.2) < 0.01 and out["svg"] == "<svg"
    assert any("MYMACRO" in u for u in out["u"])


def test_u12_outputs_list_offers_view_for_gerber_files_only():
    node_out = _node("globalThis.onAct=()=>{};const g=require(%s);console.log(JSON.stringify([g.GERBER_FILE.test('a.GTL'),g.GERBER_FILE.test('a.zip'),g.GERBER_FILE.test('a.csv')]))"
                     % json.dumps(str(UI / "js" / "views" / "gerbview.js")))
    assert node_out == [True, False, False]
    assert "gerber-view" in js("views/outputs.js")
    assert "gerbview.js" in (UI / "index.html").read_text(encoding="utf-8")


def test_u13_risk_button_cannot_be_read_as_make_gerbers():
    led = js("views/ledger.js")
    assert "Make it anyway" not in led and "yes: 'Accept risk'" in led
