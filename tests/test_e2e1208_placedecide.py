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
