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
    o = _run(stubs + shell[i:j] + ";process.stdout.write(JSON.stringify({a:nowChip('stage:pcb','pcb'),b:nowChip('stage:pcb','bom')}));", tmp_path)
    assert o["a"] is None and o["b"]["label"] == "Fix the board"       # Q-#5: on its own page the header says it, no chip repeats it
    assert "nowTopChip" not in (JS / "views" / "previews.js").read_text(encoding="utf-8")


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


def _agent_item(i, title, detail, refs=None, check=None):
    it = {"kind": "hand_step", "state": "open", "severity": "warn", "source": "agent", "check": check or {"type": "manual"}, "history": [], "reason": "",
          "opened_sha256": "", "last_check": None, "created": "t", "page": "", "id": f"F-{i}", "key": f"k{i}", "title": title, "detail": detail}
    if refs is not None:
        it["refs"] = refs
    return it


def test_review1_track_action_items_without_refs_go_stale(empty):
    import ledger
    doc = ledger.load(empty)
    doc["items"].append(_agent_item(910, "Move C12 closer", "C12 at 6.61 mm from the pin is too far."))      # no refs, as ledger.track makes it
    doc["seq"] = 910
    ledger._save(empty, doc)
    ledger.sync_placement(empty, [])
    assert ledger.load(empty)["items"][0].get("stale_measure") is True


def test_review4_numbers_that_are_not_distances_do_not_go_stale(empty):
    import ledger
    doc = ledger.load(empty)
    doc["items"] += [_agent_item(911, "Route C12", "Route C12 with a 0.5 mm track.", ["C12"]), _agent_item(912, "Pad", "C12 pad 1.2 mm wide.", ["C12"])]
    doc["seq"] = 912
    ledger._save(empty, doc)
    ledger.sync_placement(empty, [])
    assert not any(i.get("stale_measure") for i in ledger.load(empty)["items"])


def test_review2_a_drc_check_does_not_clear_the_stale_mark(empty):
    import ledger
    doc = ledger.load(empty)
    doc["items"].append({**_agent_item(913, "Move C12 closer", "C12 at 6.61 mm from the pin; clearance too small", ["C12"], {"type": "drc_clean"}), "stale_measure": True})
    doc["seq"] = 913
    ledger._save(empty, doc)
    orig = ledger.check_item
    ledger.check_item = lambda project, it, runner=None: {"status": "fail", "detail": "still there", "evidence": None}
    try:
        it = ledger.mark_done(empty, "F-913")
    finally:
        ledger.check_item = orig
    assert it.get("stale_measure") is True


def test_review5_place_drops_drc_check_results_of_the_previous_board(empty):
    import ledger
    doc = ledger.load(empty)
    for i, t in ((920, "drc_clean"), (921, "drc_rule")):
        it = _agent_item(i, "Clearance near U1", "A DRC violation near U1.", check={"type": t})
        it["check_result"] = {"status": "fail", "detail": "still 1 violation on the saved board"}
        it["last_check"] = {"sha256": "old", "status": "fail"}
        doc["items"].append(it)
    doc["seq"] = 921
    ledger._save(empty, doc)
    ledger.sync_placement(empty, [])                         # Place (replace)
    for it in ledger.load(empty)["items"]:
        assert not it.get("check_result"), it                # it measured the board the new placement replaced
        assert it.get("last_check")                          # its sha makes the next "Done, check again" run on the new board


@needs_node
@pytest.mark.parametrize("ctype,want,never", [("manual", "measure it again in Altium", "check again"),
                                               ("drc_clean", "measure it again in Altium", "check again"),
                                               ("placement", "check again", "measure it again")])
def test_review5_the_stale_note_says_check_again_only_where_a_check_measures_it(tmp_path, ctype, want, never):
    js = (JS / "views" / "ledger.js").read_text(encoding="utf-8")
    i = js.index("function ledgerItemHTML")
    fn = js[i:js.index("\n}\n", i) + 3]
    stubs = ("const esc=s=>String(s);const LEDGER_STATE={open:['Open','']};let ledgerBusy='';const btn=()=>'';const ledgerIsOpen=()=>true;"
             "const LEDGER_DID={},LEDGER_WHY={};const tag=()=>'';const plural=(n,w)=>n+' '+w;")
    it = {"id": "F-1", "state": "open", "stale_measure": True, "check": {"type": ctype}, "title": "t", "detail": "d", "history": []}
    r = subprocess.run([shutil.which("node"), "-e", stubs + fn + f"try{{process.stdout.write(ledgerItemHTML({json.dumps(it)}))}}catch(e){{process.stdout.write('ERR '+e)}}"],
                       capture_output=True, text=True, encoding="utf-8")
    note = r.stdout[r.stdout.index("lg-stale"):] if "lg-stale" in r.stdout else r.stdout
    note = note[:note.index("</p>")] if "</p>" in note else note
    assert want in note and never not in note, r.stdout[:500]


@needs_node
def test_c10_the_refusal_chip_draws_the_save_button_beside_it(tmp_path):
    kit, prev = (JS / "kit.js").read_text(encoding="utf-8"), (JS / "views" / "previews.js").read_text(encoding="utf-8")

    def fn(src, name, end):
        i = src.index(name)
        return src[i:src.index(end, i)]
    code = (fn(kit, "const NA_OPEN", "function kv(") + fn(prev, "function pvSaveOffer", "function pvNoteActs") + fn(prev, "function pvResultChip", "/* Layout's notes"))
    stubs = ("const kesc=s=>String(s).replace(/&/g,'&amp;').replace(/\"/g,'&quot;').replace(/</g,'&lt;');const esc=kesc;"
             "const btn=(l,o)=>`<button data-act=\"${o.act}\" data-step=\"${o.step||''}\">${l}</button>`;"
             "let S={},pvBusy='',pvNote={pcb:{kind:'bad',text:'Altium refused a step: the board is open in Altium with unsaved changes.',warnings:[],step:'place',"
             "saveOffer:{step:'place',replace:true}}};const pvResume=()=>{};const PV_STEPS={};const pvLaterOk=()=>false,pvCauseGone=()=>false;"
             "const pvNoteActs=()=>'';const pvUnsyncedBtns=()=>'';const pvCompact=(t,w)=>({head:t,rest:'',warnings:w});const groupWarnings=()=>[];const pvSeedNote=()=>null;const plural=(n,w)=>n+' '+w;const pvMoreOpen={};const pvHistListHTML=()=>'';")
    out = _run(stubs + code + ";process.stdout.write(JSON.stringify(noticeArea('pcb',[pvResultChip('pcb')])));", tmp_path)
    acts = out[out.index('pv-chip-acts'):]
    assert 'data-act="altium-save-board"' in acts[:acts.index("</span>")]
    assert out.index('class="pv-chip ') < out.index("pv-chip-acts")       # the one button kept beside its chip (kit.js keep)


@needs_node
def test_s1b_the_layout_notice_area_draws_the_now_chip(tmp_path):
    kit, shell = (JS / "kit.js").read_text(encoding="utf-8"), (JS / "shell.js").read_text(encoding="utf-8")
    i = kit.index("const NA_OPEN")
    na = kit[i:kit.index("function kv(", i)]
    j = shell.index("/* ---------- THE one Now (S1)")
    nowc = shell[j:shell.index("\n}\n", shell.index("function nowHeaderHTML")) + 3]
    now = [{"id": "stage:pcb", "what": "Fix the board", "why": "2 unrouted", "page": "pcb", "act": "go:pcb", "blocks": True, "tone": "bad"}]
    stubs = ("const kesc=s=>String(s).replace(/&/g,'&amp;').replace(/\"/g,'&quot;');const esc=kesc;const STAGE_TITLES={pcb:'Layout'};const btn=()=>'';const menu=()=>'';"
             f"let S={{now:{json.dumps(now)}}};")
    out = _run(stubs + na + nowc + ";process.stdout.write(JSON.stringify(noticeArea('pcb',[nowChip('stage:pcb','bom')])));", tmp_path)
    assert "Fix the board" in out and 'data-page-of="pcb"' in out
