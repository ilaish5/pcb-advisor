"""UX C2 / C20: the not-linked banner is not shown on Settings (where the link is made) or on idea/BOM steps; no Open Settings button on Settings."""
import json
import re
import subprocess

from test_wave4_verify_fixes import _node_bin
from ui_source import UI

READY = (UI / "js" / "ready.js").read_text(encoding="utf-8")


def _run(main, side, problem):
    ids = re.search(r"const READY_LINK_VIEWS = .*?;", READY).group(0)
    alt = re.search(r"const READY_ALTIUM_IDS = .*?;", READY).group(0)
    fn = re.search(r"const readyOnView = .*?\n", READY).group(0)
    code = f"const mainView=()=>{json.dumps(main)}, sideView=()=>{json.dumps(side)};\n{alt}\n{ids}\n{fn}\nconsole.log(JSON.stringify(readyOnView({json.dumps(problem)})));"
    return json.loads(subprocess.run([_node_bin(), "-e", code], capture_output=True, text=True, check=True).stdout)


def test_link_banner_views():
    assert _run("settings", "", {"id": "link"}) is False
    assert _run("idea", "", {"id": "link"}) is False
    assert _run("bom", "", {"id": "link"}) is False
    assert _run("sch", "", {"id": "link"}) is True
    assert _run("bom", "pcb", {"id": "link"}) is True
    assert _run("settings", "", {"id": "altium"}) is True


def test_no_open_settings_button_on_settings():
    assert "p.page === 'settings' && typeof mainView === 'function' && mainView() === 'settings'" in READY


def test_start_project_remembers_last_and_tells_once():
    boot = (UI / "js" / "boot.js").read_text(encoding="utf-8")
    fn = re.search(r"let startNote = '';\nfunction startProject\(def\) \{.*?\n\}\n", boot, re.S).group(0)
    def run(store, projects):
        code = (f"const st={json.dumps(store)}; const lsGet=k=>k in st?st[k]:null, lsSet=(k,v)=>{{st[k]=v}};\n"
                f"const PROJECTS={json.dumps(projects)};\n{fn}\nconst r=startProject('demo');console.log(JSON.stringify([r,startNote,st]));")
        return json.loads(subprocess.run([_node_bin(), "-e", code], capture_output=True, text=True, check=True).stdout)
    ps = [{"name": "demo", "title": "demo"}, {"name": "mine", "title": "Mine"}]
    r, note, st = run({}, ps)
    assert r == "demo" and "New project" in note and st["pcb-start-told"] == "1"
    assert run({"pcb-last-project": "mine"}, ps)[:2] == ["mine", ""]
    assert run({"pcb-last-project": "gone", "pcb-start-told": "1"}, ps)[:2] == ["demo", ""]
    assert "lsSet('pcb-last-project', PROJECT)" in boot
