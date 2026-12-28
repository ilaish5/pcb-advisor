"""E2E 2026-12-08, lane H: G05 rest (honest "Board unfinished") and T13 rest (unrouted nets on an unrouted board are not JLC-reject)."""
import json
import pathlib
import shutil
import subprocess

import pytest

import order_note
import readiness
import store

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT_JS = (REPO / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
UNR = "Un-Routed Net Constraint"
SHORT = "Short-Circuit Constraint (Allowed=No) (All),(All)"


def _record(project, rules, unrouted=0):
    drc = {"rules": rules, "total": sum(rules.values()), "unrouted": unrouted, "clean": not rules, "complete": True, "violations": []}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": "", "drc": drc}
    (store.pdir(project) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")


def _routed(monkeypatch, value):
    import board_results
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    monkeypatch.setattr(readiness, "board_routed", lambda project: value)


def test_t13_unrouted_board_counts_not_routed_not_reject(empty, monkeypatch):
    _record(empty, {UNR: 155, SHORT: 2}, unrouted=155)
    _routed(monkeypatch, False)
    d = readiness.drc_open(empty)
    assert d["not_routed"] == 155 and d["by_class"]["JLC-reject"] == 2
    assert sum(d["by_class"].values()) + d["not_routed"] == d["total"]
    items = {i["id"]: i for i in readiness.summary(empty)["items"]}
    assert items["not_routed"]["count"] == 155 and items["drc_reject"]["count"] == 2
    assert readiness.manifest_block(empty)["drc_not_routed"] == 155


@pytest.mark.route_gate
def test_t13_unrouted_board_stays_unorderable_with_route_next(empty, monkeypatch):
    _record(empty, {UNR: 155}, unrouted=155)
    _routed(monkeypatch, False)
    assert readiness.drc_open(empty)["by_class"]["JLC-reject"] == 0
    assert readiness.override_current(empty) is None
    assert "Route board" in store.manufacturing_block(empty)


def test_t13_unknown_board_keeps_the_old_count(empty, monkeypatch):
    _record(empty, {UNR: 155}, unrouted=155)
    _routed(monkeypatch, True)                 # unknown or with copper: no relabel on a guess
    d = readiness.drc_open(empty)
    assert d["not_routed"] == 0 and d["by_class"]["JLC-reject"] == 155


def test_t13_order_note_says_not_routed_yet(empty, monkeypatch):
    _record(empty, {UNR: 7}, unrouted=7)
    _routed(monkeypatch, False)
    assert "7 net(s) not routed yet" in order_note.build(empty)


@pytest.mark.route_gate
def test_g05_really_unrouted_is_unfinished_with_count(empty, monkeypatch):
    _record(empty, {UNR: 12}, unrouted=12)
    _routed(monkeypatch, True)
    b = readiness.board_state(empty)
    assert b["kind"] == "unfinished" and "12" in b["text"]


def test_g05_made_anyway_rejects_say_accepted_risks_not_unfinished(empty, monkeypatch):
    _record(empty, {SHORT: 3})
    _routed(monkeypatch, True)
    assert readiness.board_state(empty)["kind"] == "unfinished"          # not passed yet
    readiness.make_anyway(empty)
    b = readiness.board_state(empty)
    assert b["kind"] == "accepted" and b["text"].startswith("made with accepted risks")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_g05_outputs_tag_follows_the_kind():
    i = OUT_JS.index("function outBoardOpen")
    j = OUT_JS.index('/* "Made" for the wording')
    script = (OUT_JS[i:j] + "\nlet K='accepted';const stageOf=()=>({board_open:'x',board_open_kind:K});\n"
              "console.log(outBoardKind());K='';console.log(outBoardKind());")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout.split()
    assert out == ["accepted", "unfinished"]
    assert "Made with accepted risks" in OUT_JS


# ---- review fixes
@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_r1_outputs_ready_row_is_open_and_says_not_routed_yet():
    i = OUT_JS.index("function outReadyCard")
    j = OUT_JS.index("onAct('out-make-anyway'")
    ready = {"drc": {"state": "checked", "total": 155, "scope": "155 violation(s) in all", "not_routed": 155,
                     "by_class": {"JLC-reject": 0, "JLC-accept": 0, "cosmetic": 0, "unclassified": 0}},
             "items": [{"id": "not_routed", "count": 155}]}
    script = ("const esc=x=>String(x), btn=()=>'', outReady=()=>(" + json.dumps(ready) + ");\nconst outNoConditionsText=()=>'';\n"
              + OUT_JS[i:j] + "\nconsole.log(outReadyCard(true));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    first = out[out.index("<li"):out.index("</li>")]
    assert 'class="warn"' in first and "155 not routed yet" in first


def test_r2_rail_says_not_routed_yet_when_the_copper_is_gone(empty, monkeypatch):
    import board_results
    import stages
    _record(empty, {UNR: 155}, unrouted=155)
    _routed(monkeypatch, False)
    lt = board_results.latest(empty)
    split = stages._drc_split(empty, stages.board_check_of(lt))
    assert split and split["not_routed"] == 155
    st = stages.pcb_stage(empty, {"altium_ok": {"route-pcb": True}}, lt)
    assert "155 nets not routed yet" in st["reason"] and st["severity"] == "bad" and st["open"] == 155
    assert st["next"]["label"] == "Route the board"


def test_r3_make_anyway_drops_the_passed_rejects_from_the_ledger_count(empty, monkeypatch):
    import ledger
    _record(empty, {SHORT: 3})
    _routed(monkeypatch, True)
    ledger.add(empty, "drc:Short", "drc", "DRC Short: 3", page="pcb", check={"type": "drc_rule", "rule": "Short-Circuit Constraint"},
               severity="block", extra={"count": 3, "jlc_reject": True})
    before = ledger._model(empty, {})["ledger"]["items"]
    assert before and not any(i.get("passed_by_make_anyway") for i in before)
    readiness.make_anyway(empty)
    after = ledger._model(empty, {})["ledger"]["items"]
    assert all(i.get("passed_by_make_anyway") for i in after if i.get("jlc_reject"))
    assert "!i.passed_by_make_anyway" in (REPO / "ui" / "js" / "views" / "ledger.js").read_text(encoding="utf-8")


@pytest.mark.route_gate
def test_r4_unchecked_passed_by_make_anyway_is_accepted_risk(empty, monkeypatch):
    import board_results
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    monkeypatch.setattr(readiness, "board_routed", lambda project: True)
    drc = {"rules": {SHORT: 0}, "total": 0, "unrouted": 0, "clean": True, "complete": False, "violations": []}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": "", "drc": drc}
    (store.pdir(empty) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    assert readiness.board_state(empty)["kind"] == "unfinished"
    assert readiness.make_anyway_unchecked(empty)
    b = readiness.board_state(empty)
    assert b["kind"] == "accepted" and "routing not checked" in b["text"]


# ---- review round 2
@pytest.mark.route_gate
def test_r5_make_anyway_for_a_short_does_not_pass_unrouted_nets_on_a_board_with_no_copper(empty, monkeypatch):
    _record(empty, {UNR: 155, SHORT: 2}, unrouted=155)
    _routed(monkeypatch, False)
    readiness.make_anyway(empty)
    assert "Route" in store.manufacturing_block(empty)


def test_r6_make_anyway_record_and_order_note_leave_unrouted_out(empty, monkeypatch):
    _record(empty, {UNR: 155, SHORT: 2}, unrouted=155)
    _routed(monkeypatch, False)
    rec = readiness.make_anyway(empty)
    assert rec["open_by_rule"] and not any("Un-Routed" in k for k in rec["open_by_rule"])
    line = [x for x in order_note.build(empty).splitlines() if "made anyway on the student" in x]
    assert line and "Un-Routed" not in line[0]


def test_r7_ledger_keeps_the_unrouted_finding_counted_after_make_anyway(empty, monkeypatch):
    import ledger
    _record(empty, {UNR: 155, SHORT: 2}, unrouted=155)
    _routed(monkeypatch, False)
    for rule, n in (("Short-Circuit", 2), ("Un-Routed Net", 155)):
        ledger.add(empty, "drc:" + rule, "drc", f"DRC {rule}: {n}", page="pcb", check={"type": "drc_rule", "rule": rule},
                   severity="block", extra={"count": n, "jlc_reject": True})
    readiness.make_anyway(empty)
    by = {i["check"]["rule"]: i for i in ledger._model(empty, {})["ledger"]["items"]}
    assert by["Short-Circuit"].get("passed_by_make_anyway") and not by["Un-Routed Net"].get("passed_by_make_anyway")
