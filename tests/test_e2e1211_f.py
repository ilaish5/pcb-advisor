"""Lane F (live run 12/12 night): S1-b, W15-b, stale agent findings, C10."""
import json
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _run(script, tmp_path):
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_s1b_layout_notice_area_shows_the_header_now(tmp_path):
    shell = (JS / "shell.js").read_text(encoding="utf-8")
    i = shell.index("/* ---------- THE one Now (S1)")
    j = shell.index("\n}\n", shell.index("function nowHeaderHTML")) + 3
    now = [{"id": "stage:pcb", "what": "Fix the board", "why": "2 unrouted", "page": "pcb", "act": "go:pcb", "blocks": True, "tone": "bad"}]
    stubs = ("const STAGE_TITLES={pcb:'Layout'};const esc=s=>String(s);const btn=()=>'';const menu=()=>'';"
             f"let S={{now:{json.dumps(now)}}};")
    o = _run(stubs + shell[i:j] + ";process.stdout.write(JSON.stringify({a:nowTopChip('pcb'),b:nowTopChip('bom')}));", tmp_path)
    assert o["a"]["label"] == "Fix the board" and o["a"]["tone"] == "bad" and o["b"] is None
    assert "nowTopChip('pcb')" in (JS / "views" / "previews.js").read_text(encoding="utf-8")


# ---- W15-b / F-stale: a Place measures a new placement; every result that measured the previous one goes
def test_w15b_place_clears_the_old_placement_check_result(empty):
    import ledger
    far = "C11 is 8.9 mm from U1 pin 9 (VDD): the practice asks 3 mm"
    ledger.sync_placement(empty, [far])
    doc = ledger.load(empty)
    doc["items"][0]["check_result"] = {"status": "pass", "detail": "C11 is within the practice on the saved board"}
    doc["items"][0]["last_check"] = {"sha256": "old", "status": "pass"}
    ledger._save(empty, doc)
    ledger.sync_placement(empty, [far])                      # Place (replace) again
    it = ledger.load(empty)["items"][0]
    assert not it.get("check_result") and not it.get("last_check")


def test_fstale_agent_finding_quoting_a_measurement_goes_stale_after_place(empty):
    import ledger
    doc = ledger.load(empty)
    base = {"kind": "hand_step", "state": "open", "severity": "warn", "source": "agent", "check": {"type": "manual"}, "history": [], "reason": "",
            "opened_sha256": "", "last_check": None, "created": "t", "page": ""}
    doc["items"] += [
        {**base, "id": "F-901", "key": "k1", "title": "Move C12 closer to the chip", "detail": "C12 at 6.61 mm from the pin is too far.", "refs": ["C12"]},
        {**base, "id": "F-902", "key": "k2", "title": "Set the track width", "detail": "Use 0.3 mm for C12 power.", "refs": ["C12"]},
        {**base, "id": "F-903", "key": "k3", "title": "Check the crystal", "detail": "no numbers", "refs": ["Y1"]}]
    doc["seq"] = 903
    ledger._save(empty, doc)
    ledger.sync_placement(empty, [])
    by = {i["id"]: i for i in ledger.load(empty)["items"]}
    assert by["F-901"].get("stale_measure")
    assert not by["F-902"].get("stale_measure") and not by["F-903"].get("stale_measure")
    assert ledger.public(by["F-901"])["stale_measure"]


def test_c10_the_refusal_chip_carries_the_save_button_beside_it():
    js = (JS / "views" / "previews.js").read_text(encoding="utf-8")
    chip = js[js.index("function pvResultChip"):js.index("function pcbStatusHTML")]
    assert "pvSaveOffer(n, pvBusy)" in chip and "altium-save-board" in chip and "acts: soBtn" in chip
