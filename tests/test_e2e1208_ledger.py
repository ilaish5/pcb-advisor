"""E2E 2026-12-08, lane B (ledger and gates): G01-G10, T06, T13, T14. No Altium: fakes and synthetic records only."""
import json
import pathlib
import shutil
import subprocess

import pytest

import board_results
import ledger
import order_note
import readiness
import stages
import store
import turn_effects

REPO = pathlib.Path(__file__).resolve().parent.parent
LEDGER_JS = (REPO / "ui" / "js" / "views" / "ledger.js").read_text(encoding="utf-8")

SHORT = "Short-Circuit Constraint (Allowed=No) (All),(All)"


def _record(project, rules):
    drc = {"rules": rules, "total": sum(rules.values()), "unrouted": 0, "clean": not rules, "complete": True, "violations": []}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": "", "drc": drc}
    (store.pdir(project) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")


def _drc_item(project, rule, count):
    it = ledger.add(project, f"drc:{rule}", "drc", f"DRC {rule}: {count} violations", page="pcb", check={"type": "drc_rule", "rule": rule},
                    severity="block", extra={"count": count, "jlc_reject": True})
    return it


# ---- G02
def test_g02_long_reason_is_kept_whole_and_a_cut_is_flagged(empty):
    it = ledger.add(empty, "k", "hand_step", "Widen the keepout", page="pcb")
    why = "the vendor confirmed this gap is fine " * 30       # about 1100 characters
    r = ledger.accept(empty, it["id"], why)
    assert r["reason"] == why.strip() and not r.get("reason_cut")
    it2 = ledger.add(empty, "k2", "hand_step", "Another keepout", page="pcb")
    huge = "a reason in words " * 400
    r2 = ledger.accept(empty, it2["id"], huge)
    assert len(r2["reason"]) == ledger.REASON_CAP and "reason_cut" in ledger.public(r2)


# ---- G03
def test_g03_one_defect_worded_twice_is_one_finding(empty):
    a = ledger.stable_key("hand_step", "Move J2 to clear the clearance error", "")
    b = ledger.stable_key("hand_step", "J2 is too close: fix the clearance by moving it", "")
    assert a and a == b
    ledger._action(empty, {"type": "ledger.track", "title": "Move J2 to clear the clearance error", "page": "pcb"}, None)
    ledger._action(empty, {"type": "ledger.track", "title": "J2 is too close: fix the clearance by moving it", "page": "pcb"}, None)
    items = ledger.load(empty)["items"]
    assert len(items) == 1 and "too close" in items[0]["title"]       # the repeat updated the open finding


# ---- G04
def test_g04_one_open_set_excludes_limits_accepted_and_duplicates(empty):
    ledger.add(empty, "a", "hand_step", "One", page="pcb")
    ledger.add(empty, "b", "hand_step", "Two", page="")
    c = ledger.add(empty, "c", "hand_step", "Three", page="pcb")
    ledger.add(empty, "l", "limit", "A limit", page="outputs")
    ledger.accept(empty, c["id"], "checked on the board, it is fine")
    cnt = ledger.counts(ledger.load(empty))
    assert cnt["open_total"] == 2 and cnt["open_by_page"] == {"pcb": 1, "": 1}


def test_g04_the_list_never_cuts_an_open_finding(empty):
    for i in range(80):
        it = ledger.add(empty, f"k{i}", "hand_step", f"Step {i}", page="pcb")
        if i < 70:
            ledger.accept(empty, it["id"], "checked on the board, fine")
    out = ledger._model(empty, {})["ledger"]
    assert sum(1 for i in out["items"] if i["state"] == "open") == 10


# ---- G05 / G06 / G07 / G08
def test_g05_accepting_the_rule_unblocks_the_gate_and_the_note_names_it(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    _record(empty, {SHORT: 3})
    assert readiness.drc_open(empty)["by_class"]["JLC-reject"] == 3 and readiness.reject_block(empty)
    it = _drc_item(empty, "Short-Circuit", 3)
    with pytest.raises(ValueError):
        ledger.accept(empty, it["id"], "the fab can fix this for me")          # needs make anyway
    ledger.accept(empty, it["id"], "the fab can fix this for me", make_anyway=True)
    d = readiness.drc_open(empty)
    assert d["by_class"]["JLC-reject"] == 0 and d["total"] == 0 and d["by_rule"] == {} and not readiness.reject_block(empty)
    assert d["accepted"][0]["rule"] == "Short-Circuit" and d["accepted"][0]["anyway"]
    note = order_note.build(empty, facts={"layers": 2, "tenting": None, "vias": None, "notes": [], "stack": "x"})
    assert "made anyway" in note and "Short-Circuit" in note and "0 open" in note
    assert "accepted risks" not in note.lower() or "- none" not in note.split("## Accepted risks")[1].split("##")[0]


def test_g07_gate_text_has_no_empty_brackets_and_points_to_a_real_button(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    _record(empty, {"Un-Routed Net Constraint": 2})
    monkeypatch.setattr(readiness, "drc_open", lambda p: {"state": "checked", "by_class": {"JLC-reject": 2, "JLC-accept": 0, "cosmetic": 0, "unclassified": 0},
                                                          "by_rule": {}, "total": 2})
    txt = readiness.reject_block(empty)
    assert "()" not in txt and "Before you order" in txt
    assert "Before you order" in (REPO / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")       # the section the text names exists


# ---- G09 / G10
def _model(empty):
    return {"sheets": [{"id": "01", "title": "Power"}]}


def test_g10_no_draw_offer_without_a_netlist(empty, monkeypatch):
    monkeypatch.setattr(store, "sheet_ids", lambda p: [])
    monkeypatch.setattr(store, "sheet_docs", lambda p: [])
    st = stages.sch_stage(empty, _model(empty))
    assert st["next"]["label"] != "Draw in Altium"
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    assert stages.sch_stage(empty, _model(empty))["next"]["label"] == "Draw in Altium"


def test_g09_schematic_is_not_green_before_erc_and_done_when_findings_are_accepted(empty, monkeypatch):
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    monkeypatch.setattr(store, "sheet_docs", lambda p: ["x"])
    monkeypatch.setattr(stages, "_erc", lambda p: None)
    assert stages.sch_stage(empty, _model(empty))["state"] == "in_progress"
    monkeypatch.setattr(stages, "_erc", lambda p: {"state": "violations", "counts": {"errors": 2, "warnings": 0, "total": 2}})
    assert stages.sch_stage(empty, _model(empty))["state"] == "issues"
    monkeypatch.setattr(stages, "_erc", lambda p: {"state": "clean", "counts": {"errors": 0, "warnings": 0, "total": 0}})
    assert stages.sch_stage(empty, _model(empty))["state"] == "clean"
    assert "'done'" in (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


# ---- T06
def test_t06_a_tracked_finding_is_not_nothing_changed_and_a_sentence_is_no_finding(empty):
    assert "Nothing was changed" in turn_effects.text([], [], review=True)
    assert "Nothing was changed" not in turn_effects.text([], [], review=True, tracked=["F-006"])
    ledger.annotate_reply(empty, "Move C9 by hand in Altium, then press Done.", [])
    assert ledger.load(empty)["items"] == []
    it = ledger.add(empty, "k", "hand_step", "Move C9", source="agent")
    text, ids = ledger.annotate_reply(empty, "Move C9 by hand.", [f"ledger.track:{it['id']}"])
    assert ids == [it["id"]] and "Tracked on your Findings list" in text


# ---- T13
def test_t13_unrouted_nets_on_an_unrouted_board_are_not_routed_yet_not_reject():
    rules = {"Un-Routed Net Constraint": 155}
    note = board_results.class_note(rules, [], 155, None, True, routed=False)
    assert "155 not routed yet" in note and "0 JLC-reject" in note
    assert "155 open connection(s)" in board_results.class_note(rules, [], 155, None, True, routed=True)   # O8: not a fab minimum


# ---- T14
def test_t14_a_part_waiting_on_its_pins_is_never_also_listed_as_checked():
    import pin_decisions
    rows = [{"line": "U1", "basis": "datasheet_page"}, {"line": "U2", "basis": "datasheet_page"}]
    assert pin_decisions._one_status(rows, {"U1"}) == [{"line": "U2", "basis": "datasheet_page"}]


# ---- G01 / G04 UI (pure helpers run in node)
@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_g01_g04_a_finding_with_another_or_no_page_is_listed_and_counted_once():
    i = LEDGER_JS.index("function ledgerIsOpen")
    j = LEDGER_JS.index("function ledgerItemHTML")
    script = LEDGER_JS[i:j] + """
const items = [{id:'F-1', page:'pcb', state:'open'}, {id:'F-2', page:'', state:'open'}, {id:'F-3', page:'sch', state:'student_fixed'},
  {id:'F-4', page:'pcb', state:'accepted'}, {id:'F-5', page:'pcb', state:'open', kind:'limit'}];
const pcb = ledgerSplit(items, 'pcb'), out = ledgerSplit(items, 'outputs');
console.log(JSON.stringify({mine: pcb.mine.map(x => x.id), other: pcb.other.map(x => x.id), out: out.mine.map(x => x.id), n: ledgerOpenCount(items)}));
"""
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    got = json.loads(r.stdout)
    assert got == {"mine": ["F-1", "F-4"], "other": ["F-2", "F-3"], "out": ["F-1", "F-2", "F-3", "F-4"], "n": 3}
    assert "On other pages" in LEDGER_JS


# ---- review fixes
def test_t13_unknown_board_content_is_never_relabelled(empty, monkeypatch):
    monkeypatch.setattr(stages, "_linked_pcb", lambda p: None)            # not linked
    assert readiness.board_routed(empty) is True
    monkeypatch.setattr(stages, "_linked_pcb", lambda p: pathlib.Path("/nonexistent/x.PcbDoc"))       # unreadable
    stages._PCB_MEMO.clear()
    assert readiness.board_routed(empty) is True
    import altium
    monkeypatch.setattr(altium, "read_pcbdoc", lambda p: {"components": [{"ref": "U1"}], "tracks": []})
    monkeypatch.setattr(stages, "_stat", lambda p: (1, 1))
    stages._PCB_MEMO.clear()
    assert readiness.board_routed(empty) is False                          # read, parts, no copper: the one case that is "not routed yet"


def test_g09_an_unrelated_accepted_finding_does_not_make_the_schematic_done(empty, monkeypatch):
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    monkeypatch.setattr(store, "sheet_docs", lambda p: ["x"])
    monkeypatch.setattr(stages, "_erc", lambda p: {"state": "violations", "seq": 4, "counts": {"errors": 2, "warnings": 0, "total": 2}})
    it = ledger.add(empty, "e", "hand_step", "Rename the sheet", page="sch")
    ledger.accept(empty, it["id"], "done it by hand in Altium")
    assert stages.sch_stage(empty, _model(empty))["state"] == "issues"
    e = ledger.add(empty, "erc:4", "drc", "ERC run 4: 2 violations", page="sch", check={"type": "erc", "seq": 4}, extra={"count": 2})
    ledger.accept(empty, e["id"], "checked on the schematic, fine")
    assert stages.sch_stage(empty, _model(empty))["state"] == "done"


def test_g08_make_anyway_is_written_into_the_order_note(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    _record(empty, {SHORT: 3})
    facts = {"layers": 2, "tenting": None, "vias": None, "notes": [], "stack": "x"}
    assert "made anyway on the student's decision" not in order_note.build(empty, facts=facts)
    readiness.make_anyway(empty)
    note = order_note.build(empty, facts=facts)
    assert "made anyway on the student's decision" in note and "Short-Circuit" in note


def test_g09_real_erc_path_makes_one_item_per_run_one_click_to_done_and_not_primary(empty, monkeypatch):
    import erc_results
    monkeypatch.setattr(erc_results, "_stale", lambda project, rec: False)       # no Altium project file here
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    monkeypatch.setattr(store, "sheet_docs", lambda p: ["x"])
    erc_results.record(empty, "erc", {"complete": True, "clean": False, "n_errors": 2, "n_warnings": 1, "total": 3})
    ledger.view(empty)
    ledger.view(empty)                                          # the same run is never a second item
    erc_items = [i for i in ledger.load(empty)["items"] if (i.get("check") or {}).get("type") == "erc"]
    assert len(erc_items) == 1 and erc_items[0]["count"] == 3 and erc_items[0]["page"] == "sch"
    assert stages.sch_stage(empty, _model(empty))["state"] == "issues"
    ledger.accept(empty, erc_items[0]["id"], ledger.ERC_DEFAULT_REASON)       # the one-click default reason passes the reason rule
    assert stages.sch_stage(empty, _model(empty))["state"] == "done"
    # a new run: the old item is closed, the new one is open again
    erc_results.record(empty, "erc", {"complete": True, "clean": False, "n_errors": 1, "n_warnings": 0, "total": 1})
    ledger.view(empty)
    assert stages.sch_stage(empty, _model(empty))["state"] == "issues"
    assert "one-click" in LEDGER_JS or "ERC_DEFAULT" in LEDGER_JS


def test_g09_a_schematic_in_issues_is_not_the_primary_stage():
    sts = [{"id": "sch", "state": "issues", "primary": False}, {"id": "pcb", "state": "not_started", "primary": False}]
    stages._mark_primary(sts)
    assert [s["primary"] for s in sts] == [False, True]


def test_t14_the_written_manifest_lists_a_waiting_part_only_as_unverified(empty, monkeypatch):
    import pin_decisions
    risk = {"line": "U1", "refs": ["U1"], "mpn": "X", "basis": "datasheet_page", "ts": "", "reason": "", "evidence": []}
    monkeypatch.setattr(pin_decisions, "risks", lambda p, real=False: [risk])
    monkeypatch.setattr(store, "pins_to_resolve", lambda p, **k: [{"line": "U1", "refs": ["U1"], "status": "unverified"}])
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: "1 part unverified")
    pin_decisions.write_manifest(empty)
    man = json.loads(next((store.pdir(empty) / "exports").glob("*_order_manifest.json")).read_text(encoding="utf-8"))
    assert [r["line"] for r in man["unverified"]] == ["U1"]
    assert not man["checked_by_datasheet_page"] and not man["accepted_risks"]


def test_g03_two_different_placement_steps_on_the_same_parts_both_stay(empty):
    ledger._action(empty, {"type": "ledger.track", "title": "Move C5 next to U1's VDD pin", "page": "pcb"}, None)
    ledger._action(empty, {"type": "ledger.track", "title": "Rotate C5 and U1 so the via fits", "page": "pcb"}, None)
    titles = [i["title"] for i in ledger.load(empty)["items"]]
    assert len(titles) == 2 and any("Move C5" in t for t in titles) and any("Rotate" in t for t in titles)


def test_w10_a_part_the_library_model_agrees_on_stays_unverified_as_one_fact(empty, monkeypatch):
    import pin_decisions
    import pin_model
    monkeypatch.setattr(pin_decisions, "risks", lambda p, real=False: [])
    rows = [{"line": "D1", "refs": ["D1"], "status": "unverified"}, {"line": "U9", "refs": ["U9"], "status": "unverified"}]
    monkeypatch.setattr(store, "pins_to_resolve", lambda p, **k: rows)
    monkeypatch.setattr(pin_model, "verified_lines", lambda p: [{"line": "D1", "refs": ["D1"], "mpn": "X", "basis": "library_model", "reason": "pins match the library model", "evidence": []}])
    seen = []
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: seen.append([r["line"] for r in rows]) or "")
    pin_decisions.write_manifest(empty)
    man = json.loads(next((store.pdir(empty) / "exports").glob("*_order_manifest.json")).read_text(encoding="utf-8"))
    assert [r["line"] for r in man["unverified"]] == ["D1", "U9"] and man["verified_by_library_model"] == []
    by = {r["line"]: r for r in man["unverified"]}
    assert by["D1"]["library_model_agrees"] is True and by["D1"]["library_reason"] == "pins match the library model"
    assert "library_model_agrees" not in by["U9"]
    assert seen == [["D1", "U9"]]


# ---- W9 (WIN-RUN 11/12): the made-anyway record names the rules; the note counts them once, as accepted risk
SLIVER = "Minimum Solder Mask Sliver (Gap=6mil) (All),(All)"


def _sliver_record(project, n_reject=3, n_ok=2):
    lines = [f"{SLIVER}: Between Pad A and Pad B [2mil]"] * n_reject + [f"{SLIVER}: Between Pad A and Pad B [9mil]"] * n_ok
    drc = {"rules": {SLIVER: n_reject + n_ok}, "total": n_reject + n_ok, "unrouted": 0, "clean": False, "complete": True, "violations": lines}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": "", "drc": drc}
    (store.pdir(project) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")


def test_w9_made_anyway_names_the_rule_counts_and_the_note_counts_them_once(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    monkeypatch.setattr(readiness, "board_routed", lambda p: True)
    _sliver_record(empty)
    assert readiness.drc_open(empty)["by_class"]["JLC-reject"] == 3
    rec = readiness.make_anyway(empty)
    assert rec["open_by_rule"] == {"Minimum Solder Mask Sliver": 3}
    note = order_note.build(empty, facts={"layers": 2, "tenting": None, "vias": None, "notes": [], "stack": "x"})
    open_sec = note.split("## Open DRC items")[1]
    assert "made anyway on the student's decision: Minimum Solder Mask Sliver 3" in open_sec
    assert "2 open" in open_sec and "Minimum Solder Mask Sliver 2" in open_sec and "Minimum Solder Mask Sliver 5" not in open_sec
    risks = note.split("## Accepted risks")[1].split("##")[0]
    assert "Minimum Solder Mask Sliver" in risks and "3" in risks and "made anyway" in risks


# ---- W12 (WIN-RUN 11/12): a reason written for other violations is not kept on the finding
def _obj(a, b):
    return {"rule": "Minimum Solder Mask Sliver", "a": a, "b": b, "count": 1}


def test_w12_the_old_reason_is_dropped_when_the_violations_change(empty):
    it = ledger.add(empty, "drc:Sliver", "drc", "DRC Sliver: 11 violations", "J1 pads", page="pcb", check={"type": "drc_rule", "rule": "Sliver"},
                    extra={"count": 11, "jlc_reject": True, "objects": [_obj("pad J1-1", "pad J1-2")]})
    ledger.accept(empty, it["id"], "J1 USB-C library footprint: 0.098 mm dams, verify at JLC", make_anyway=True)
    ledger.reopen(empty, it["id"], "the board file changed")
    # the same violations again: the reason still describes them
    again = ledger.add(empty, "drc:Sliver", "drc", "DRC Sliver: 11 violations", "J1 pads", page="pcb",
                       extra={"count": 11, "objects": [_obj("pad J1-1", "pad J1-2")]})
    assert again["reason"].startswith("J1 USB-C")
    # other parts, other count: the note describes other objects
    other = ledger.add(empty, "drc:Sliver", "drc", "DRC Sliver: 96 violations", "U1 pads", page="pcb",
                       extra={"count": 96, "objects": [_obj("pad U1-1", "pad U1-2")]})
    assert other["reason"] == "" and not other.get("accepted_anyway")
    assert any("J1 USB-C" in h["note"] for h in other["history"])        # the history still holds it
    assert "J1 USB-C" not in json.dumps({k: v for k, v in other.items() if k != "history"})


def test_w12_an_old_acceptance_with_no_record_of_its_subject_does_not_keep_its_reason(empty):
    ledger.add(empty, "drc:S2", "drc", "DRC S2: 5 violations", "x", page="pcb", extra={"count": 5, "objects": []})
    doc = ledger.load(empty)
    doc["items"][0].update(reason="an older reason about J1", state="open")
    ledger._save(empty, doc)
    got = ledger.add(empty, "drc:S2", "drc", "DRC S2: 5 violations", "x", page="pcb", extra={"count": 5, "objects": []})
    assert got["reason"] == ""


# ---- W14 (WIN-RUN 11/12): the title follows the class: unrouted nets on a board with no copper are "not routed yet", not a reject
def test_w14_an_unrouted_finding_follows_the_board_state_and_drops_the_false_history(empty, monkeypatch):
    UNR = "Un-Routed Net Constraint"
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: "h1")
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    drc = {"rules": {UNR: 155}, "total": 155, "unrouted": 155, "clean": False, "complete": True, "violations": [f"{UNR}: Between Net A and Net B"] * 155}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": "h1", "drc": drc}
    (store.pdir(empty) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    monkeypatch.setattr(readiness, "board_routed", lambda p: True)
    it = next(i for i in ledger.sync_drc(empty)["items"] if i["key"] == "drc:Un-Routed Net")
    assert "not routed yet" not in it["title"]
    monkeypatch.setattr(readiness, "board_routed", lambda p: False)
    it = next(i for i in ledger.sync_drc(empty)["items"] if i["key"] == "drc:Un-Routed Net")
    assert "not routed yet" in it["title"] and "rejects" not in it["title"]
    assert not any("rejects" in h["note"] for h in it["history"])        # the earlier wording was about another class
