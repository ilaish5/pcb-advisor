"""Batch B3 review defects (13/12): each fix is generic and pinned here."""
import pathlib
import zipfile

import pytest

import qty_text
import readiness
import store

REPO = pathlib.Path(__file__).resolve().parent.parent


def _ui(name):
    return (REPO / "ui" / name).read_text(encoding="utf-8")


# 1: `row` is defined before nopnRow calls it (a const in its temporal dead zone throws ReferenceError)
def test_d1_row_is_declared_before_nopn_row_uses_it():
    js = _ui("js/views/outputs.js")
    card = js[js.index("function outReadyCard"):]
    assert card.index("const row = ") < card.index("const nopnRow")


# 2: a number before a dimension word, and a designator list after "for", are no quantity
@pytest.mark.parametrize("text", ["4 pin connector", "2 pin JST connector", "3 mm LEDs", "5 mm LED indicator", "Bulk cap for U1/U2",
                                  "Status LED for USB/UART activity", "2 way switch", "1 row header"])
def test_d2_no_false_count(text):
    assert qty_text.text_count(text) is None
    assert qty_text.warning(text, "", ["J1"]) == ""


@pytest.mark.parametrize("text,n", [("2 resistors", 2), ("pull-ups on SDA+SCL", 2), ("pull-downs for CC1/CC2", 2), ("two 0603 resistors", 2)])
def test_d2_real_counts_remain(text, n):
    assert qty_text.text_count(text) == n


# 3: a download failure is "no footprint" only when the part was not built
def test_d3_a_built_part_keeps_its_note():
    raw = "EasyEDA C2837: download failed (no network)"
    assert store.plain_library_issue(raw) == "no footprint could be made from the supplier's data"
    assert store.plain_library_issue(raw, built=True) == raw
    assert store.library_issue_labels({"issues": [raw], "built": True}) != store.library_issue_labels({"issues": [raw]})
    assert store.library_issue_labels({"issues": [raw]}) == ["no footprint could be made from the supplier's data"]


# 4: the replacement's build verdict never reads the old part's code
def test_d4_swap_card_does_not_use_the_old_parts_code(empty):
    import partlib
    d = partlib.library_dir(empty) / "easyeda" / "C111"
    d.mkdir(parents=True)
    (d / "lib.kicad_sym").write_text("x", encoding="utf-8")
    store.propose_bom(empty, "U3", {"refs": ["U3"], "value": "IC", "package": "0603", "mpn": "A", "lcsc": "C111"}, new=True)
    for p in store.proposals(empty):
        store.decide(empty, p["id"], "approved")
    rec = store.propose_bom(empty, "U3", {"mpn": "B", "package": "SMD"})
    assert rec["build_known"] is False and "C111" not in rec["build_note"]
    rec = store.propose_bom(empty, "U3", {"mpn": "B", "package": "SMD", "lcsc": "C111"})
    assert rec["build_known"] is True


# 5: the order zip says it is not finished
def test_d5_zip_names_a_stale_or_unmade_part_and_lines_without_lcsc(empty, monkeypatch):
    import jlc_upload
    import lineage
    import workspace
    exports = workspace.project_dir(empty) / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    name = workspace.safe_name(empty)
    with zipfile.ZipFile(exports / f"{name}_gerbers.zip", "w") as z:
        z.writestr("a.GTL", "G")
    (exports / f"{name}_BOM_jlc.csv").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: {"files": [{"name": "a.GTL"}], "missing": []})
    rec = {"output": f"exports/{name}_BOM_jlc.csv"}
    monkeypatch.setattr(lineage, "latest", lambda p: {lineage._key(p, exports / f"{name}_BOM_jlc.csv"): rec})
    monkeypatch.setattr(lineage, "check", lambda p, r: {"status": "stale"})
    from skills import export_bom
    monkeypatch.setattr(export_bom, "table", lambda p, f="generic": {"needs_lcsc": ["R7"]})
    res = jlc_upload.order_package(empty)
    assert res["stale_assembly"] == ["BOM"] and res["missing_assembly"] == ["CPL"] and res["needs_lcsc"] == ["R7"]
    assert any("older than the design" in w for w in res["warnings"]) and any("R7" in w for w in res["warnings"])
    js = _ui("js/views/outputs.js")
    h = js[js.index("onAct('jlc-order-zip'"):js.index("onAct('gen-altium-outputs'")]
    assert "r.warnings" in h and "r.pins_warning" in h


# 6: a line with an MPN and no LCSC code asks for the code; the readiness count is the BOM csv's own
def test_d6_find_lcsc_action_for_lines_with_an_mpn():
    out = _ui("js/views/outputs.js")
    assert "act: 'bom-find-lcsc'" in out and "act: 'bom-find-mpn'" in out
    bom = _ui("js/views/bom.js")
    assert "onAct('bom-find-lcsc'" in bom and "Keep the same part number" in bom


def test_d6_readiness_count_is_the_jlc_csv_needs_lcsc(empty, monkeypatch):
    from skills import export_bom
    monkeypatch.setattr(export_bom, "table", lambda p, f="generic": {"needs_lcsc": ["R7", "R9"]})
    monkeypatch.setattr(store, "bom", lambda p, write=False: [{"key": "R7", "refs": ["R7"]}, {"key": "R9", "refs": ["R9"], "nobuy": True}])
    assert readiness.lines_without_supplier_pn(empty) == ["R7"]
