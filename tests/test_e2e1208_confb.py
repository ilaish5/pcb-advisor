"""Confusion backlog rows 5 and 12 (batch B): one-click reasons by finding kind; one list of datasheets to check by hand. No Altium."""
import json
import pathlib
import shutil
import subprocess

import pytest

import ledger

REPO = pathlib.Path(__file__).resolve().parent.parent
LEDGER_JS = (REPO / "ui" / "js" / "views" / "ledger.js").read_text(encoding="utf-8")

SAMPLES = [("drc", {"type": "drc_rule", "rule": "r"}), ("drc", {"type": "erc", "seq": 1}), ("hand_step", {"type": "manual"}),
           ("hand_step", None), ("placement", {"type": "placement"}), ("limit", None)]


def test_every_kind_has_presets_that_are_valid_reasons():
    for k in ledger.KINDS:
        assert k in ledger.REASON_PRESETS, k
    for kind, check in SAMPLES:
        ps = ledger.reason_presets({"kind": kind, "check": check})
        assert ps
        assert all(len(p) >= ledger.MIN_REASON for p in ps)


@pytest.mark.parametrize("kind,check", SAMPLES)
def test_one_click_accept_stores_the_preset_readably(empty, kind, check):
    it = ledger.add(empty, f"k:{kind}:{(check or {}).get('type')}", kind, "A finding about a part", page="pcb", check=check)
    pre = ledger.public(it)["presets"]
    assert pre
    for p in pre:
        got = ledger.accept(empty, it["id"], p)
        assert got["reason"] == p
        ledger.reopen(empty, it["id"])


def test_honest_presets_are_offered_for_hand_steps():
    ps = ledger.reason_presets({"kind": "hand_step", "check": {"type": "manual"}})
    assert any("datasheet" in p for p in ps) and any("still to verify" in p for p in ps)


def test_the_chosen_reason_reaches_the_accepted_manifest(empty):
    it = ledger.add(empty, "h:1", "hand_step", "Check pin one", page="sch", check={"type": "manual"})
    ledger.accept(empty, it["id"], "I checked it against the datasheet or a standard")
    assert any(a["reason"] == "I checked it against the datasheet or a standard" for a in ledger.accepted_for_manifest(empty))


NODE_PRE = """const acts = {}; globalThis.onAct = (n, f) => { acts[n] = f; };
globalThis.esc = s => String(s); globalThis.S = {ledger: {items: []}};
let picks = null; const api_calls = [];
globalThis.askPick = async o => { picks = o.choices; return o.choices[1] || o.choices[0]; };
globalThis.askChoice = async () => true; globalThis.toast = () => {};
globalThis.api = async (u, b) => { api_calls.push([u, b]); return {}; }; globalThis.refresh = async () => {};
"""


def _node(script, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    start = LEDGER_JS.index("const LEDGER_PLC")
    end = LEDGER_JS.index("onAct('ledger-reopen'")
    (tmp_path / "t.js").write_text(NODE_PRE + LEDGER_JS[start:end] + script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_node_the_dialog_shows_the_presets_of_the_finding_and_one_pick_stores_it(tmp_path):
    out = _node("""
S.ledger.items = [{id: 'F-1', presets: ['First reason here', 'Second reason here']}, {id: 'F-2', presets: ['Only one reason']}];
(async () => {
  await acts['ledger-accept'](null, {lid: 'F-1', did: '1'});
  const a = [picks, api_calls.slice()]; api_calls.length = 0; picks = null;
  await acts['ledger-accept'](null, {lid: 'F-2'});
  console.log(JSON.stringify({a, b: [picks, api_calls]}));
})();""", tmp_path)
    assert out["a"][0] == ["First reason here", "Second reason here"]
    assert out["a"][1][0][1]["reason"] == "Second reason here"
    assert out["b"][0] is None and out["b"][1][0][1]["reason"] == "Only one reason"      # one preset: one click, no dialog


def test_node_missing_presets_never_store_a_claim_on_the_students_behalf(tmp_path):
    out = _node("""
(async () => {
  const res = {};
  await acts['ledger-accept'](null, {lid: 'F-9', plc: '1'}); res.plc = api_calls.splice(0);
  await acts['ledger-accept'](null, {lid: 'F-9', erc: '1'}); res.erc = api_calls.splice(0);
  await acts['ledger-accept'](null, {lid: 'F-9', did: '1'}); res.other = api_calls.splice(0);
  S.ledger.items = [];
  globalThis.refresh = async () => { S.ledger.items = [{id: 'F-9', presets: ['Fresh one', 'Fresh two']}]; };
  await acts['ledger-accept'](null, {lid: 'F-9'}); res.fresh = [picks, api_calls.splice(0)];
  console.log(JSON.stringify(res));
})();""", tmp_path)
    assert out["plc"][0][1]["reason"].startswith("Accepted as designed")
    assert out["erc"][0][1]["reason"] == "Accepted ERC result"
    assert out["other"] == []                                              # unknown finding, still no presets after a refresh: nothing stored
    assert out["fresh"][0] == ["Fresh one", "Fresh two"]                   # refreshed, then the dialog opens with the right list


def test_accept_buttons_do_not_ask_for_a_typed_reason():
    assert "Say in a sentence" not in LEDGER_JS and "You say in a sentence" not in LEDGER_JS and "You need a reason" not in LEDGER_JS
    assert "Accept with a reason" not in LEDGER_JS


# ---- row 12: one list "check these by hand" -------------------------------------------------------------------------------------------

def test_by_hand_list_is_a_subset_of_pins_to_resolve_and_names_only_unreadable_datasheets(empty, monkeypatch):
    import pin_decisions
    import store
    rows = [{"line": "a", "refs": ["U1"], "mpn": "X1", "status": "unverified", "decidable": True, "issues": ""},
            {"line": "b", "refs": ["U2"], "mpn": "X2", "status": "unverified", "decidable": False, "issues": ""},
            {"line": "c", "refs": ["U3"], "mpn": "X3", "status": "unverified", "decidable": True, "issues": ""},
            {"line": "d", "refs": ["U4"], "mpn": "X4", "status": "mismatch", "decidable": True, "issues": ""}]
    monkeypatch.setattr(store, "pins_to_resolve", lambda *a, **k: rows)
    monkeypatch.setattr(store, "library_view", lambda p: [{"line": "a", "ds_unreadable": True}, {"line": "b", "ds_unreadable": True},
                                                          {"line": "c", "ds_unreadable": False}, {"line": "d", "ds_unreadable": True}])
    monkeypatch.setattr(store, "bom", lambda p, write=False: [{"key": k, "refs": [], "datasheet": k + ".pdf"} for k in "abcd"])
    monkeypatch.setattr(pin_decisions, "questions", lambda p, r=None: [])
    w = pin_decisions.waiting(empty)
    assert [h["line"] for h in w["by_hand"]] == ["a", "b"]       # not-yet-decidable rows are in the list too; a conflict has its own look
    assert {h["line"] for h in w["by_hand"]} <= {r["line"] for r in store.pins_to_resolve(empty)}
    assert w["parts"] == 4 and w["by_hand"][0]["datasheet"] == "a.pdf"


PINS_JS = (REPO / "ui" / "js" / "views" / "pins.js").read_text(encoding="utf-8")
VIEWER_JS = (REPO / "ui" / "js" / "viewer.js").read_text(encoding="utf-8")


def test_the_viewer_fits_the_width():
    assert "view=FitH" in VIEWER_JS and "#page=" in VIEWER_JS


def _chip(waiting, now_record, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = PINS_JS[PINS_JS.index("function pinsByHandHTML"):PINS_JS.index("function dfmRecheckBusyNow")]
    pre = ("globalThis.esc = s => String(s); globalThis.btn = (t, o) => '<b data-src=\"' + (o && o.src) + '\">' + (o && o.html || t) + '</b>';\n"
           "globalThis.refsLabel = r => r.join(','); globalThis.pinsNum = n => String(n); globalThis.dfmRecheckBusyNow = () => false;\n"
           "globalThis.pinsConfirmAllBtn = () => ''; globalThis.pinsBulkGroups = () => []; globalThis.dfmRecheckBusy = false;\n"
           "const W = " + json.dumps(waiting) + ";\n"
           "globalThis.pinsWaiting = () => W; globalThis.pinsCount = k => W[k] || 0;\n"
           "globalThis.nowChip = " + ("(id, here, x) => ({k: 'now:' + id, label: 'HEADER', ...x})" if now_record else "() => null") + ";\n")
    (tmp_path / "c.js").write_text(pre + src + "\nconsole.log(JSON.stringify(pinsWaitingChip()));\n", encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "c.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


HAND = [{"line": "a", "refs": ["U1"], "datasheet": "a.pdf"}, {"line": "b", "refs": ["U7"], "datasheet": "b.pdf"}]


@pytest.mark.parametrize("now_record", [True, False])
def test_node_the_one_chip_panel_lists_the_by_hand_parts(tmp_path, now_record):
    chip = _chip({"questions": 0, "to_confirm": 0, "conflicts": 0, "groups": [], "by_hand": HAND}, now_record, tmp_path)
    assert chip is not None
    assert "U1" in chip["panel"] and "U7" in chip["panel"] and "2 datasheets" in chip["panel"] and 'data-src="a.pdf"' in chip["panel"]
    if not now_record:
        assert chip["label"] == "2 datasheets to check by hand"


def test_node_the_label_stays_the_waiting_label_when_parts_wait_and_no_list_means_no_chip(tmp_path):
    chip = _chip({"questions": 1, "to_confirm": 3, "conflicts": 0, "groups": [], "by_hand": HAND}, False, tmp_path)
    assert chip["label"] == "3 parts wait for your confirmation" and "U7" in chip["panel"]
    assert _chip({"questions": 0, "by_hand": []}, False, tmp_path) is None
