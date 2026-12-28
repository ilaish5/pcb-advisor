"""E2E 2026-12-08, lane K (G11): a placement the placer could not make fit a datasheet practice is a warning the student decides on:
one Findings item per kind+parts, deduped over re-placements, closed when a later placement no longer reports it, accepted in one click,
listed in the order note, never blocking."""
import pathlib

import ledger

REPO = pathlib.Path(__file__).resolve().parent.parent
LEDGER_JS = (REPO / "ui" / "js" / "views" / "ledger.js").read_text(encoding="utf-8")

CAP = "C7 is 6.4 mm from U2 pin 9 VDD: place it as close as possible (see the regulator datasheet's layout section)"
CAP_2 = "C7 is 5.1 mm from U2 pin 9 VDD: place it as close as possible (see the regulator datasheet's layout section)"
XTAL = "C3 (load capacitor of Y1) is 9.0 mm from Y1 pad 2; place it next to the crystal (limit 3 mm, this tool's threshold)"
ESD = ("D1 is 14.0 mm from J2 pin 3 (net DP); an ESD part belongs next to the connector on the connector-to-IC data path "
       "(limit 5 mm, this tool's threshold)")
NOISE = "the saved board outline is [0, 0, 50, 40] mm"


def _items(p):
    return [i for i in ledger.load(p)["items"] if i["kind"] == "placement"]


def test_each_distance_warning_is_one_item_on_the_layout_page(empty):
    ledger.sync_placement(empty, [CAP, XTAL, ESD, NOISE])
    its = _items(empty)
    assert len(its) == 3 and all(i["state"] == "open" and i["page"] == "pcb" and i["severity"] == "warn" for i in its)
    assert all(i["check"]["type"] == "placement" for i in its)


def test_same_warning_again_is_not_duplicated_even_with_other_numbers(empty):
    ledger.sync_placement(empty, [CAP])
    ledger.sync_placement(empty, [CAP_2])
    assert len(_items(empty)) == 1 and "5.1" in _items(empty)[0]["title"]


def test_warning_gone_in_a_later_placement_closes_the_item(empty):
    ledger.sync_placement(empty, [CAP, XTAL])
    ledger.sync_placement(empty, [XTAL])
    st = {i["title"][:2]: i["state"] for i in _items(empty)}
    assert st == {"C7": "closed", "C3": "open"}


def test_accept_is_one_click_with_default_reason_and_stays_over_replacement(empty):
    ledger.sync_placement(empty, [CAP])
    it = _items(empty)[0]
    r = ledger.accept(empty, it["id"], ledger.PLACEMENT_DEFAULT_REASON)
    assert r["state"] == "accepted" and r["reason"]
    ledger.sync_placement(empty, [CAP_2])
    assert _items(empty)[0]["state"] == "accepted" and len(_items(empty)) == 1
    assert ledger.counts(ledger.load(empty))["open_total"] == 0


def test_open_placement_warning_does_not_block(empty):
    ledger.sync_placement(empty, [CAP])
    assert ledger.counts(ledger.load(empty))["blocking"] == 0


def test_accepted_placement_is_in_the_order_note(empty):
    ledger.sync_placement(empty, [CAP])
    ledger.accept(empty, _items(empty)[0]["id"], ledger.PLACEMENT_DEFAULT_REASON)
    acc = ledger.accepted_for_manifest(empty)
    assert acc and acc[0]["kind"] == "placement" and "C7" in acc[0]["title"]


def test_ui_has_one_click_accept_and_no_i_did_it_for_placement():
    assert "Accept as designed" in LEDGER_JS
    assert "manual = it.kind === 'hand_step'" in LEDGER_JS      # the unverifiable "I did it" stays hand_step only


# ---- review round 1
import pytest


def test_key_ignores_pin_names_and_the_measured_to_part(empty):
    ledger.sync_placement(empty, [CAP])
    ledger.accept(empty, _items(empty)[0]["id"], "")
    ledger.sync_placement(empty, ["C7 is 6.0 mm from U3 pin 48 VDD1: place it as close as possible (see the regulator datasheet's layout section)"])
    its = _items(empty)
    assert len(its) == 1 and its[0]["state"] == "accepted"


def test_crystal_load_caps_of_two_crystals_stay_two_items(empty):
    a = "C3 (load capacitor of Y1) is 9.0 mm from Y1 pad 2; place it next to the crystal"
    b = "C3 (load capacitor of Y2) is 9.0 mm from Y2 pad 2; place it next to the crystal"
    ledger.sync_placement(empty, [a, b])
    assert len(_items(empty)) == 2


def test_accept_without_reason_records_default_on_placement(empty):
    ledger.sync_placement(empty, [CAP])
    r = ledger.accept(empty, _items(empty)[0]["id"], "")
    assert r["state"] == "accepted" and r["reason"] == ledger.PLACEMENT_DEFAULT_REASON


def test_other_items_still_refuse_an_empty_reason(empty):
    it = ledger.add(empty, "k", "hand_step", "Widen the keepout", page="pcb")
    with pytest.raises(ValueError):
        ledger.accept(empty, it["id"], "")


def _sha(monkeypatch, sha="a" * 64):
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: sha)


def test_check_again_closes_when_the_saved_board_no_longer_has_it(empty, monkeypatch):
    _sha(monkeypatch)
    ledger.sync_placement(empty, [CAP])
    monkeypatch.setattr(ledger, "_placement_now", lambda p: ([], {"C7"}))
    r = ledger.mark_done(empty, _items(empty)[0]["id"])
    assert r["state"] == "closed"


def test_check_again_keeps_it_open_when_still_there(empty, monkeypatch):
    _sha(monkeypatch)
    ledger.sync_placement(empty, [CAP])
    monkeypatch.setattr(ledger, "_placement_now", lambda p: ([CAP_2], {"C7"}))
    r = ledger.mark_done(empty, _items(empty)[0]["id"])
    assert r["state"] == "open" and r["check_result"]["status"] == "fail"


def test_check_again_never_passes_what_it_cannot_measure(empty, monkeypatch):
    _sha(monkeypatch)
    ledger.sync_placement(empty, [CAP])
    monkeypatch.setattr(ledger, "_placement_now", lambda p: ([], set()))       # no pad of C7 on the saved board
    r = ledger.mark_done(empty, _items(empty)[0]["id"])
    assert r["state"] == "student_fixed" and r["check_result"]["status"] == "not_checked"


def test_accepted_item_with_a_farther_part_reopens_with_the_new_text(empty):
    ledger.sync_placement(empty, [CAP])
    ledger.accept(empty, _items(empty)[0]["id"], "")
    far = CAP.replace("6.4 mm", "15.0 mm")
    ledger.sync_placement(empty, [far])
    it = _items(empty)[0]
    assert it["state"] == "open" and "15.0 mm" in it["title"]
    assert any("6.4 mm" in h["note"] for h in it["history"])
    assert not ledger.accepted_for_manifest(empty)


def test_accepted_item_with_a_nearer_part_stays_accepted_with_the_new_text(empty):
    ledger.sync_placement(empty, [CAP])
    ledger.accept(empty, _items(empty)[0]["id"], "")
    ledger.sync_placement(empty, [CAP_2])
    it = _items(empty)[0]
    assert it["state"] == "accepted" and "5.1 mm" in it["title"]
    assert "6.4 mm" not in ledger.accepted_for_manifest(empty)[0]["title"]


def test_accepted_item_with_another_problem_reopens(empty):
    a = "C3 (load capacitor of Y1) is 2.0 mm from Y1 pad 2; place it next to the crystal"
    b = "C3 (load capacitor of Y1) is 2.0 mm from the IC oscillator pin, farther than Y1 (1.0 mm): the load cap sits beyond the crystal"
    ledger.sync_placement(empty, [a])
    ledger.accept(empty, _items(empty)[0]["id"], "")
    ledger.sync_placement(empty, [b])
    assert _items(empty)[0]["state"] == "open"


def test_ui_offers_check_again_and_accept_for_placement():
    i = LEDGER_JS.index("const placement")
    seg = LEDGER_JS[i:i + 900]
    assert "ledger-done" in seg and "Accept as designed" in seg
