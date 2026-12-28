"""Review fixes of the UX 16 batch: a drawn sheet with check findings is drawn; a stale pin note never asks for a redraw; a mixed reply
makes no msg: item and the full join list closes the older ones; a skipped sheet keeps the drawn sheets' notes; no crystal by designator."""
import ledger
import serve
import stages
import store
from skills import render_sheet
from test_cross_sheet_nets import three_sheets, joins
from test_unverified_pins import _sheet


def _log(project, **rec):
    store.append(project, "altium-log.jsonl", {"ts": store.now(), **rec})


def test_a_drawn_sheet_with_check_findings_is_drawn_not_undrawn(empty):
    _sheet(empty)
    msg = "sheet 01: C1 is a polarized capacitor with its + pin on the lower net"
    _log(empty, op="sheet-docs", sheet_docs={"01": "Main.SchDoc"})
    _log(empty, op="draw-schematic", sheet_docs={"01": "Main.SchDoc"}, problems=[msg], check_problems=[msg])
    assert store.undrawn_sheets(empty) == ([], [])
    mismatch = "sheet 01: R1 is not on the sheet"        # a mismatch with the netlist is still "not drawn"
    _log(empty, op="draw-schematic", sheet_docs={"01": "Main.SchDoc"}, problems=[msg, mismatch], check_problems=[msg])
    assert store.undrawn_sheets(empty) == (["01"], [])


def test_a_stale_pin_note_never_turns_the_stage_amber_or_offers_a_redraw(empty, monkeypatch):
    _sheet(empty)
    _log(empty, op="sheet-docs", sheet_docs={"01": "Main.SchDoc"})
    _log(empty, op="draw-schematic", sheet_docs={"01": "Main.SchDoc"}, problems=[])
    monkeypatch.setattr(store, "redraw_needed", lambda p: ["01"])
    monkeypatch.setattr(store, "pin_gaps", lambda p: {"open": [], "unlisted": []})
    monkeypatch.setattr(store, "pad_gaps", lambda p: {"pads": [], "nopad": []})
    monkeypatch.setattr(store, "draft_parts", lambda p: [])
    st = stages.sch_stage(empty, {"sheets": [{"id": "01"}]})
    assert "redraw" not in st["reason"].lower() and st["next"]["label"] != "Draw again" and st["severity"] != "warn"


def test_a_mixed_reply_makes_no_msg_item_and_the_full_list_closes_the_old_ones(empty):
    three_sheets(empty)
    old_msg = ledger.add(empty, "msg:0123456789abcd", "hand_step", "Check that NRST connects across sheets", source="agent")
    old_sk = ledger.add(empty, "sk:hand_step:netlist:", "hand_step", "Check that NRST joins across sheets", source="agent")
    text = "Open the project in Altium and check that NRST connects across sheets. Then move C3 0.5 mm from U1 in Altium."
    ledger.track_message(empty, text)
    items = ledger.view(empty)["items"]
    [full] = joins(empty)
    assert not [i for i in items if i["key"].startswith("msg:") and i["state"] in ledger.OPEN_STATES]
    by_id = {i["id"]: i for i in items}
    assert by_id[old_msg["id"]]["state"] == "closed" and by_id[old_sk["id"]]["state"] == "closed" and full["state"] == "open"


class _Skipping:
    class BridgeError(ValueError):
        pass

    @staticmethod
    def draw_schematic(project, sheet=None, replace=False):
        return {"sheets": ["C:\\x\\Main.SchDoc"], "parts": 3, "nets": [], "warnings": ["01 had hand edits that you took in with Update from Altium"],
                "problems": ["sheet 01: C1 is a polarized capacitor reversed"], "skipped": [{"sheet": "02", "why": "too big"}]}


def test_a_skipped_sheet_keeps_what_the_drawn_sheets_found(empty):
    _sheet(empty)
    try:
        serve._drawn(_Skipping, empty, None, False)
    except _Skipping.BridgeError as exc:
        said = str(exc)
        assert said.startswith("Sheet 02 was NOT drawn") and "too big" in said
        assert "polarized capacitor reversed" in said and "hand edits" in said
        assert exc.result["problems"] and exc.result["warnings"]
    else:
        raise AssertionError("the skipped sheet must raise")


def test_no_crystal_by_designator():
    pins = [{"num": "1", "net": "A"}, {"num": "2", "net": "B"}]
    assert render_sheet.part_kind({"ref": "X1", "pins": pins}) == "box"          # IEC 81346: X is a connector or terminal
    assert render_sheet.part_kind({"ref": "Y1", "pins": pins}) == "box"
    assert render_sheet.part_kind({"ref": "Y1", "pins": pins, "kind": "crystal"}) == "xtal"
    assert render_sheet.part_kind({"ref": "Y1", "pins": pins, "footprint": "Crystal_HC49-U"}) == "xtal"
