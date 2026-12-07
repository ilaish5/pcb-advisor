"""A23: the Findings list and the Check board banner use one classification (a mapped rule is a fab reject only when a line measures below the minimum)."""
import json

import board_results
import ledger
import readiness
import store

RING = "Minimum Annular Ring Constraint (Min=8mil) (All): Minimum Annular Ring: (0.2mm < 0.8mm) Pad J1-1(1mm,2mm) on Multi-Layer Actual Hole Size = 0.2mm"
TEXT = 'Board Clearance Constraint (Gap=0mil) (All): Board Outline Clearance(Outline Edge): (Collision < 12mil) Between Board Edge And Text "H3" (1114mil,2923mil) on Top Overlay'
SILK_TRACK = ("Board Clearance Constraint (Gap=0mil) (All): Board Outline Clearance(Outline Edge): (5.315mil < 12mil) Between Board Edge And Track "
              "(10.236mil,344.488mil)(10.236mil,444.488mil) on Top Overlay")
EDGE = "Board Clearance Constraint (Gap=0mil) (All): Board Outline Clearance(Outline Edge): (Collision < 12mil) Between Board Edge And Track (1mm,2mm)(3mm,2mm) on Top Layer"
PAD_VIA = "Clearance Constraint (Gap=6mil) (All),(All): Clearance Constraint: (0.05mm < 0.1mm) Between Pad U1-1(1mm,2mm) on Top Layer And Via (1.1mm,2mm) from Top Layer to Bottom Layer"
CLEARANCE = "Clearance Constraint (Gap=6mil) (All),(All)"
RING_RULE = "Minimum Annular Ring Constraint (Min=8mil) (All)"
BOARD_RULE = "Board Clearance Constraint (Gap=0mil) (All)"


def test_silk_objects_over_the_outline_are_cosmetic_but_copper_is_a_reject():
    assert readiness.line_class(TEXT) == "cosmetic"
    assert readiness.line_class(SILK_TRACK) == "cosmetic"
    assert readiness.line_class(EDGE) == "JLC-reject"
    assert readiness.line_class(RING) == "JLC-accept"


def _check(project, rule, lines, monkeypatch, total=None):
    sha = "a" * 64
    n = len(lines) if total is None else total
    drc = {"rules": {rule: n}, "total": n, "complete": True, "violations": lines}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": sha, "drc": drc}
    (store.pdir(project) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    monkeypatch.setattr(board_results, "_stale", lambda p, r: False)
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: sha)
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    ledger.sync_drc(project)
    return [i for i in ledger.load(project)["items"] if i["kind"] == "drc"]


def test_ledger_accepted_ring_is_not_a_reject(empty, monkeypatch):
    items = _check(empty, RING_RULE, [RING], monkeypatch)
    assert items[0]["jlc_reject"] is False and items[0]["severity"] == "warn"


def test_ledger_silk_on_outline_is_not_a_reject(empty, monkeypatch):
    items = _check(empty, BOARD_RULE, [TEXT, SILK_TRACK], monkeypatch)
    assert items[0]["jlc_reject"] is False


def test_ledger_edge_copper_is_a_reject(empty, monkeypatch):
    items = _check(empty, BOARD_RULE, [EDGE], monkeypatch)
    assert items[0]["jlc_reject"] is True and items[0]["severity"] == "block"


def test_an_unclassified_line_keeps_the_rule_name_answer(empty, monkeypatch):
    assert readiness.line_class(PAD_VIA) == "unclassified"
    items = _check(empty, CLEARANCE, [PAD_VIA], monkeypatch)
    assert items[0]["jlc_reject"] is True and items[0]["severity"] == "block"


def test_violations_the_report_does_not_list_keep_the_rule_name_answer(empty, monkeypatch):
    items = _check(empty, RING_RULE, [RING], monkeypatch, total=3)
    assert items[0]["jlc_reject"] is True


def test_sync_updates_severity_of_an_item_stored_with_the_old_flag(empty, monkeypatch):
    ledger.add(empty, "drc:Minimum Annular Ring", "drc", "DRC Minimum Annular Ring: 1 violation", "x", page="pcb",
               check={"type": "drc_rule", "rule": "Minimum Annular Ring"}, severity="block", extra={"jlc_reject": True})
    items = _check(empty, RING_RULE, [RING], monkeypatch)
    assert len(items) == 1 and items[0]["jlc_reject"] is False and items[0]["severity"] == "warn"


RING_BAD = RING.replace("Actual Hole Size = 0.2mm", "Actual Hole Size = 0.1mm").replace("(0.2mm <", "(0.1mm <")


def test_a_mixed_row_names_both_counts_and_stays_a_reject(empty, monkeypatch):
    assert readiness.line_class(RING_BAD) == "JLC-reject" and readiness.line_class(RING) == "JLC-accept"
    items = _check(empty, RING_RULE, [RING_BAD, RING, RING], monkeypatch)
    t = items[0]["title"]
    assert items[0]["jlc_reject"] is True
    assert "1 below JLC's minimum" in t and "2 JLC accepts" in t


def test_an_all_accept_row_says_so(empty, monkeypatch):
    items = _check(empty, RING_RULE, [RING, RING], monkeypatch)
    assert "all within JLC's minimum" in items[0]["title"] and "stricter than the fab's" in items[0]["title"]


def test_unlisted_and_unclassified_violations_are_named_not_folded_into_accept(empty, monkeypatch):
    items = _check(empty, RING_RULE, [RING], monkeypatch, total=3)
    t = items[0]["title"]
    assert "1 JLC accepts" in t and "2 not listed in the report" in t and "all within" not in t


TRACK_TRACK = ("Clearance Constraint (Gap=6mil) (All),(All): Clearance Constraint: (0.2mm < 0.25mm) Between Track (1mm,2mm)(3mm,2mm) on Top Layer "
               "And Track (1mm,2.2mm)(3mm,2.2mm) on Top Layer")


def test_a_not_judged_line_is_not_said_to_have_no_size(empty, monkeypatch):
    assert readiness.line_class(TRACK_TRACK) == "JLC-accept" and readiness.line_class(PAD_VIA) == "unclassified"
    items = _check(empty, CLEARANCE, [TRACK_TRACK, PAD_VIA], monkeypatch)
    t = items[0]["title"]
    assert items[0]["jlc_reject"] is True
    assert "1 JLC accepts" in t and "1 not judged" in t and "no measured size" not in t
