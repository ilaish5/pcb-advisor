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
