"""Batch AJ: UX findings of the 13/12 live run (route wording and visibility, DRC kept after a no-op route, stale check is amber,
value compare of Update from Altium, Draw refuses unsynced saved edits before any confirm)."""
import json
import pathlib
import subprocess

import pytest

import altium_sync
from altium import bridge
from test_hand_edits import FIX, _save_by_hand, drawn  # noqa: F401  (the fixture)
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def _fn(name):
    i = PREV.index("function " + name)
    return PREV[i:PREV.index("\n}\n", i) + 3]


def _node(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    f = tmp_path / "t.js"
    f.write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# 1. wording
def test_route_gate_says_hand_routed_nets_are_kept():
    m = PREV.index("const PV_REPLACE_WORDS")
    words = PREV[m:PREV.index("};", m)]
    assert "Route again (nets you routed by hand are kept)" in words and "hand-routed tracks are lost" not in words
    assert "Replacing removes the tracks" not in PREV and "Replace the existing routes" not in PREV


def _gate_script(s_state):
    steps = PREV[PREV.index("const PV_STEPS = {"):PREV.index("\n};\n", PREV.index("const PV_STEPS = {")) + 4]
    helpers = "\n".join(ln for ln in PREV.splitlines() if ln.startswith(("const pvKeepsHand", "const pvAskOf", "const pvAgainOf")))
    return ("const S=" + s_state + ";\nlet pvBusy='';\n" + steps + helpers
            + "\nconsole.log(JSON.stringify({ask: pvAskOf('route'), again: pvAgainOf('route'), placeAsk: pvAskOf('place')}));")


def test_the_route_gate_and_both_buttons_say_the_same_about_hand_routing(tmp_path):
    out = _node(_gate_script("{}"), tmp_path)
    assert "kept" in out["ask"] and "removes the tracks" not in out["ask"] and out["again"] == "Route again (nets you routed by hand are kept)"
    for state in ('{route_keeps_hand: false}', '{route_rest: {open: ["A"], routed: 3, no_rest: "inner copper"}}'):       # a board that cannot keep them says "removed", in the gate and the button
        out = _node(_gate_script(state), tmp_path)
        assert "removes every track" in out["ask"] and "included" in out["ask"] and out["again"] == "Route again (nets you routed by hand are removed)"
    assert "kept" not in out["again"] and out["placeAsk"].startswith("Replacing removes the copper")


def test_the_server_says_when_a_full_route_cannot_keep_hand_routing(monkeypatch):
    import board_results
    import stages
    monkeypatch.setattr(stages, "inner_copper", lambda p: [2])
    assert board_results._route_keeps_hand("p", {}) == {"route_keeps_hand": False}
    monkeypatch.setattr(stages, "inner_copper", lambda p: [])
    assert board_results._route_keeps_hand("p", {}) == {}


def test_each_action_is_in_one_place_only(tmp_path):
    script = ("const esc=x=>String(x), btn=(l,o)=>'['+l+']'; let pvBusy='';\nconst PV_STEPS={route:{again:'again'},draw:{again:'again'}};\n"
              + _fn("pvIgnoreBtn") + _fn("pvUnsyncedBtns") + _fn("pvSaveOffer") + _fn("pvNoteActs")
              + "const n={kind:'warn', unsyncedOffer:true, ignoreHand:'route', saveOffer:{step:'route'}};\n"
              "console.log(JSON.stringify({row: pvNoteActs(n,'pcb'), panel: pvNoteActs(n,'pcb',true)}));")
    out = _node(script, tmp_path)
    assert "Save in Altium and run again" in out["row"] and "Save in Altium and run again" not in out["panel"]     # the one button kept in the line (kit.js `keep`)
    for label in ("Update from Altium", "Draw anyway", "ignoring my hand routing", "Dismiss"):
        assert label in out["panel"], label                                                                      # everything else: the answer's own panel
    chip = PREV[PREV.index("function pvResultChip"):PREV.index("function pcbStatusHTML")]
    assert "keep: soBtn || undefined" in chip and "acts:" not in chip.split("return {k: page + ':step', fact")[1]    # no loose buttons beside the chip but Save
    assert "pvNoteActs(n, page, true)" in chip and "pvNoteActs(n, page)" in PREV[PREV.index("function pvStepNote"):PREV.index("let pvRunOpen")]


# 2. visibility
def test_kept_count_is_in_the_head_and_the_ignore_button_beside_the_chip(tmp_path):
    script = ("const PV_TAIL_RE=/$^/, PV_DRC_RE=/$^/; const esc=x=>String(x), btn=(l,o)=>'['+l+']'; let pvBusy='';\n" + _fn("pvSegments") + _fn("pvCompact") + _fn("pvIgnoreBtn")
              + "const t='Altium: nothing to route: every net is already connected; kept as you routed them: 1 net. To route all again, use Route again, ignoring my hand routing.; Altium DRC, every rule: Clearance 0, total 0';\n"
              "console.log(JSON.stringify({c: pvCompact(t, []), b: pvIgnoreBtn('route')}));")
    out = _node(script, tmp_path)
    assert "kept as you routed them: 1 net" in out["c"]["head"] and "To route all again" not in out["c"]["head"]
    assert "Route again, ignoring my hand routing" in out["b"]
    chip = PREV[PREV.index("function pvResultChip"):PREV.index("function pcbStatusHTML")]
    assert "pvIgnoreBtn" not in chip and "(n.ignoreHand ? pvIgnoreBtn(n.ignoreHand) : '')" in PREV     # in the answer's own panel (pvNoteActs), not loose in the line


# 4. stale is amber, never red
def test_a_stale_board_check_is_amber_check_again(empty, monkeypatch):
    import stages
    chk = {"op": "drc", "ts": 1, "total": 2, "unrouted": 0, "clean": False, "complete": True, "stopped": False, "stale": True, "rules": {"Silk To Solder Mask": 2}, "violations": 2}
    monkeypatch.setattr(stages, "board_check_of", lambda lt: chk)
    monkeypatch.setattr(stages, "_drc_split", lambda p, c: {"not_routed": 0, "fix": 2, "accept": 0, "cosmetic": 0})
    lt = {"place": {"ok": True, "seq": 0}, "route": {"ok": True, "seq": 1, "summary": {}}}
    st = stages.pcb_stage(empty, {"altium_ok": {"route-pcb": True}}, lt)
    assert st["severity"] == "warn" and st["next"]["label"] == "Check the board again" and "changed since" in st["reason"]
    chk["stale"] = False
    assert stages.pcb_stage(empty, {"altium_ok": {"route-pcb": True}}, lt)["severity"] == "bad"       # a fresh failing check is still red


# 5. values
@pytest.mark.parametrize("ref,a,b,same", [("C13", "100nF (assumed)", "100nF", True), ("C1", "100 nF", "0.1uF", True), ("C1", "100NF", "100nf", True),
                                          ("R1", "4K7", "4.7k", True), ("R2", "10k (assumed)", "10 kOhm", True), ("C2", "100nF", "10nF", False),
                                          ("U1", "STM32 F4", "stm32f4", True), ("U1", "STM32F4", "STM32F7", False)])
def test_same_value_ignores_marks_units_case_and_spaces(ref, a, b, same):
    assert altium_sync.same_value(ref, a, b) is same


@pytest.mark.parametrize("ref,a,b,same", [("C1", "100nF 16V", "100nF 50V", False), ("C1", "100nF 16V", "0.1uF 16V", True), ("R1", "10k 1%", "10k 5%", False),
                                          ("R1", "10k 1%", "10 kOhm 1%", True), ("C1", "100nF X7R", "100nF X5R", False), ("R1", "10k 1%", "10k", False)])
def test_same_value_compares_the_whole_value_tolerance_and_voltage_included(ref, a, b, same):
    assert altium_sync.same_value(ref, a, b) is same


def test_clean_value_drops_the_assumed_mark():
    assert altium_sync.clean_value("100nF (assumed)") == "100nF" and altium_sync.clean_value(" 10k  ") == "10k"


# 3. a route with nothing to do keeps or makes the board check
def test_nothing_to_route_keeps_a_check_made_on_this_file(monkeypatch):
    import board_results
    chk = {"stale": False, "drc": {"rules": {"Clearance Constraint": 0}, "total": 0, "complete": True}}
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": chk})
    monkeypatch.setattr(bridge, "run_drc", lambda *a: pytest.fail("the board is unchanged: no new check"))
    res = bridge._nothing_to_route(["LED1"], "p", "prj", "pcb")
    assert res["kept_by_hand"] == ["LED1"] and "as last checked" in res["drc_line"]
    # the numbers travel with the line: the page's tone (pvResultTone) reads them, not the sentence
    assert res["drc_total"] == 0 and res["drc_complete"] is True and res["drc_clean"] is True


def test_a_kept_check_with_violations_keeps_its_total_so_the_chip_is_not_green(monkeypatch):
    import board_results
    chk = {"stale": False, "drc": {"rules": {"Clearance Constraint": 5}, "total": 5, "complete": True}}
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": chk})
    res = bridge._nothing_to_route(["LED1"], "p", "prj", "pcb")
    assert res["drc_total"] == 5 and res["drc_complete"] is True and res["drc_clean"] is False and "total 5" in res["drc_line"]


def test_nothing_to_route_checks_a_changed_board(monkeypatch, tmp_path):
    import board_results
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": {"stale": True, "drc": {"complete": True, "total": 0, "rules": {}}}})
    drc = {"rules": {"Clearance Constraint": 0}, "total": 0, "complete": True, "violations": []}
    monkeypatch.setattr(bridge, "run_drc", lambda prj, pcb, rep: drc)
    monkeypatch.setattr(bridge, "_record_board_facts", lambda *a, **k: None)
    res = bridge._nothing_to_route(["LED1"], "p", "prj", "pcb")
    assert res["drc_total"] == 0 and res["drc_complete"] and res["drc_clean"] and "unchecked" not in res["drc_line"]
    assert board_results._drc_of("route", res)["total"] == 0       # recorded against the file as it is now


# 6. Draw refuses unsynced saved edits before any confirm
def test_draw_refuses_before_the_replace_confirm(drawn, monkeypatch):
    import store
    name, doc = drawn
    sheet = {"id": "01", "title": "IO", "parts": [{"ref": "R1", "pins": [{"num": "1", "name": "1", "net": "A"}, {"num": "2", "name": "2", "net": "B"}]}]}
    assert store.write_sheet(name, "01", sheet)["ok"]
    monkeypatch.setattr(bridge, "_sheet_doc", lambda project, prj, sid, taken=(), adopt=True, how=None: doc)
    monkeypatch.setattr(store, "check_sheet", lambda sh, refs, pending=(): ([], []))
    monkeypatch.setattr(bridge, "read_schdoc", lambda p: {}, raising=False)
    import altium.schdoc as schdoc
    monkeypatch.setattr(schdoc, "read_schdoc", lambda p: {k: [1] * 5 for k in bridge.DRAWN_KINDS})
    _save_by_hand(doc)
    with pytest.raises(bridge.BridgeError) as e:          # replace=False: the old order asked "replace?" first
        bridge.draw_schematic(name, replace=False)
    assert "not taken in yet" in str(e.value) and "Draw anyway" in str(e.value) and getattr(e.value, "unsynced_offer", False)
    assert "already has" not in str(e.value)


def test_the_unsynced_refusal_is_a_plan_time_step_refusal_before_any_preparation(drawn, monkeypatch):
    import serve
    name, doc = drawn
    sheet = {"id": "01", "title": "IO", "parts": [{"ref": "R1", "pins": [{"num": "1", "name": "1", "net": "A"}, {"num": "2", "name": "2", "net": "B"}]}]}
    import store
    assert store.write_sheet(name, "01", sheet)["ok"]
    import altium.schdoc as schdoc
    monkeypatch.setattr(schdoc, "read_schdoc", lambda p: {k: [1] * 5 for k in bridge.DRAWN_KINDS})
    monkeypatch.setattr(bridge, "_linked", lambda project: doc.parent / "x.PrjPcb")
    monkeypatch.setattr(bridge, "_sheet_doc", lambda project, prj, sid, taken=(), adopt=True, how=None: doc)
    _save_by_hand(doc)
    why = serve.step_refusal(name, "draw", {})
    assert "not taken in yet" in why and "Draw anyway" in why and doc.name in why
    assert serve.step_refusal(name, "draw", {"discard_unsynced": True}) == ""       # Draw anyway: the click is the consent
    assert serve.step_refusal(name, "place", {}) != why
    run = serve._run_step.__code__.co_names
    src = pathlib.Path(serve.__file__).read_text(encoding="utf-8")
    body = src[src.index("def _run_step"):]
    assert body.index("step_refusal(project, step, data)") < body.index("step_plan(project, step)") and "unsynced_offer" in body[:body.index("step_plan(project, step)")]
    assert run


def test_unsynced_follows_the_banner_even_without_a_tool_record(empty, tmp_path):
    import shutil

    import altium_watch
    import project
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    altium_watch.status(empty)
    doc = root / "Relay_IO.SchDoc"
    assert altium_watch.hand_edit(empty, doc) is None and not altium_watch.unsynced(empty, doc)
    _save_by_hand(doc)
    assert altium_watch.unsynced(empty, doc)                 # the banner shows it, so Draw must refuse
    altium_watch.sync(empty)
    assert not altium_watch.unsynced(empty, doc)


def test_the_page_offers_update_and_draw_anyway():
    assert "unsynced_offer" in (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "Draw anyway (your changes are lost)" in PREV and "discard_unsynced: true" in PREV
