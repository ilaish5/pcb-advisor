"""UX 25 (engineer-S4 WRONG, C98, C104, C108): a pin check made before the sheets existed is run again when they are written; a part that
is placed is never said to be on no sheet; a claim of datasheet pin reading the check does not back gets a server correction."""
import pathlib

import serve
import sources
import store
import turn_truth
import verify_part  # noqa: F401 - the skills folder is on the path as the server has it


def _add(project, key, mpn):
    store.propose_bom(project, key, {"mpn": mpn, "refs": [key]}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def _datasheet(project, rows):
    folder = sources.folder_of(project)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ABCD1234.pdf").write_bytes(b"%PDF-1.4 x")
    (folder / "ABCD1234.pdf.txt").write_text("ABCD1234 datasheet\nPin Functions\nPIN NAME DESCRIPTION\n" + "\n".join(rows) + "\n",
                                             encoding="utf-8")


def _sheet(first="VCC", second="GND"):
    return {"sections": [{"id": "A", "title": "T"}], "parts": [
        {"ref": "U1", "section": "A", "pins": [{"num": "1", "name": first, "net": "+3V3"}, {"num": "2", "name": second, "net": "GND"}]}]}


def _early_check(project):
    """The datasheet is linked and checked before any sheet exists, as in the first turn of the run."""
    _add(project, "U1", "ABCD1234")
    _datasheet(project, ["1 VCC Supply", "2 GND Ground"])
    assert store.attach_datasheet(project, "U1", "ABCD1234.pdf")["status"] == "unchecked"
    assert store.library_parts(project)["U1"]["issues"] == store.NO_SHEET_PINS


def _line(project):
    return {l["key"]: l for l in store.bom(project, write=False)}["U1"]


def test_writing_the_sheet_runs_the_check_again(empty):
    _early_check(empty)
    applied, _, refused = serve.apply_actions(empty, [{"type": "netlist.write", "sheet": "01", "data": _sheet()}])
    assert not refused and "guess" not in " ".join(applied)
    assert _line(empty)["pins_status"] == "verified"
    assert store.load_sheet(empty, "01")["parts"][0]["pins_source"] == "datasheet"


def test_changed_pins_do_not_keep_the_old_pass(empty):
    _early_check(empty)
    store.write_sheet_logged(empty, "01", _sheet())
    store.write_sheet(empty, "01", _sheet("GND", "VCC"))          # a write path with no re-check
    assert _line(empty)["pins_status"] == "unverified"
    store.write_sheet_logged(empty, "01", _sheet("GND", "VCC"))
    assert _line(empty)["pins_status"] == "mismatch"


def test_stored_old_reason_is_not_shown_for_a_placed_part(empty):
    _early_check(empty)
    store.write_sheet(empty, "01", _sheet())
    line = _line(empty)
    assert store.NO_SHEET_PINS not in line["pins_issues"] + line["library_entry"]["issues"]
    assert "Re-check datasheets" in line["pins_issues"]


def test_a_standing_accept_survives_and_the_write_can_be_undone(empty):
    _early_check(empty)
    first = store.write_sheet_logged(empty, "01", _sheet("VIN", "GND"))
    assert _line(empty)["pins_status"] == "mismatch"
    store.accept_pins(empty, "U1")
    before = store.library_parts(empty)["U1"]["pin_decision"]
    assert store.recheck_stale_pins(empty) == []
    assert store.library_parts(empty)["U1"]["pin_decision"] == before
    store.undo(empty, first["change"])                            # the pins_source mark changed by the accept is not a later write


def test_a_reading_claim_is_corrected_only_for_unchecked_pins():
    facts = {"parts": 3, "lines": 3, "pins_unchecked": ["U1", "U6"]}
    said = "I read the IC pins against their datasheets."
    assert turn_truth.msg("fix_pins", refs="U1, U6") in turn_truth.fact_lines(said, facts)
    assert turn_truth.pins_claim_correction("I checked the pins of U1-U3 against the datasheets.", facts) == turn_truth.msg("fix_pins", refs="U1")
    for ok in ("I checked U2's pins against its datasheet.", "I have not checked the pins against the datasheets.",
               "Compare the pins with the datasheet page.", "I read the datasheet for the voltage range."):
        assert turn_truth.pins_claim_correction(ok, facts) == "", ok
    assert turn_truth.pins_claim_correction(said, {"pins_unchecked": []}) == ""


def test_a_draw_checks_sheets_that_were_written_without_a_check(empty):
    _early_check(empty)
    store.write_sheet(empty, "01", _sheet())

    class Bridge:
        BridgeError = RuntimeError

        def draw_schematic(self, project, sheet, replace=False):
            assert _line(project)["pins_status"] == "verified"
            return {"sheets": [], "skipped": []}

    serve._drawn(Bridge(), empty, None, False)
    assert _line(empty)["pins_status"] == "verified"


def test_a_write_that_breaks_a_pass_says_so(empty):
    _early_check(empty)
    store.write_sheet_logged(empty, "01", _sheet())
    res = store.write_sheet_logged(empty, "01", _sheet("GND", "VCC"))
    assert any("pins of U1 differ from the datasheet" in w for w in res["warnings"])


def test_a_wired_part_with_no_datasheet_check_of_its_kind_is_left_alone(empty):
    _add(empty, "Y1", "ABCD1234")
    _datasheet(empty, ["1 OSC1 In", "2 GND Ground"])
    store.attach_datasheet(empty, "Y1", "ABCD1234.pdf")
    before = store.library_parts(empty)["Y1"]
    sheet = _sheet("OSC1", "GND")
    sheet["parts"][0]["ref"] = "Y1"
    store.write_sheet_logged(empty, "01", sheet)
    assert store.library_parts(empty)["Y1"] == before


def test_the_agent_is_told_not_to_claim_a_reading():
    assert "Say you read or checked pins against a datasheet only for" in (pathlib.Path(__file__).resolve().parent.parent / "runtime/AGENTS.md").read_text(encoding="utf-8")
