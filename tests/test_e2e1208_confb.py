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
    start = LEDGER_JS.index("const LEDGER_FALLBACK")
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
