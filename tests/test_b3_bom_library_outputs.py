"""Batch B3 (E2E 13/12): quantity vs own text, supplier part number as an order check, plain library failures, one JLC zip, pins and approve buttons."""
import pathlib
import zipfile

import pytest

import qty_text
import readiness
import store

REPO = pathlib.Path(__file__).resolve().parent.parent


def _ui(name):
    return (REPO / "ui" / name).read_text(encoding="utf-8")


# ---- C5 / C6: the exact role texts of the E2E
@pytest.mark.parametrize("role,n", [("CC1/CC2 pull-downs", 2), ("2 LEDs", 2), ("2 resistors", 2), ("SDA+SCL", 2), ("I2C pull-ups on SDA+SCL", 2)])
def test_c5_c6_exact_role_texts_state_a_count(role, n):
    assert qty_text.text_count(role) == n
    assert qty_text.warning(role, "", ["R1"])              # qty 1: one warning
    assert not qty_text.warning(role, "", [f"R{i}" for i in range(1, n + 1)])


@pytest.mark.parametrize("role", ["USB D+/D- pair", "LED on 3V3/GND", "series R for 2 LEDs", "Pull-up on 3V3", "10k/1% pull-up", "per datasheet"])
def test_c5_c6_no_false_counts(role):
    assert qty_text.text_count(role) is None


def test_c5_c6_proposal_card_carries_one_warning(empty):
    for line, role in (("R1", "CC1/CC2 pull-downs"), ("D2", "2 LEDs"), ("R3", "2 resistors"), ("R5", "SDA+SCL")):
        rec = store.propose_bom(empty, line, {"refs": [line], "value": "5.1k", "role": role}, new=True)
        assert "2 parts" in rec.get("count_warning", ""), role


# ---- C40
def test_c40_a_line_without_a_supplier_part_number_is_an_open_order_check(empty, monkeypatch):
    from skills import export_bom
    monkeypatch.setattr(export_bom, "table", lambda p, f="generic": {"needs_lcsc": ["R7"]})      # the csv table is the source (F1)
    bom = [{"key": "R7", "refs": ["R7"], "lcsc": ""}, {"key": "R8", "refs": ["R8"], "lcsc": "C25804"}, {"key": "H1", "refs": ["H1"], "nobuy": True},
           {"key": "R9", "refs": ["R9"], "dnp": True}, {"key": "R10", "refs": ["R10"], "code": "C1"}]
    assert readiness.lines_without_supplier_pn(empty, bom) == ["R7"]
    item = [i for i in readiness.summary(empty, bom)["items"] if i["id"] == "no_supplier_pn"][0]
    assert item["count"] == 1 and item["lines"] == ["R7"] and item["page"] == "bom"


def test_c40_outputs_row_has_find_a_part_per_line():
    js = _ui("js/views/outputs.js")
    assert "item('no_supplier_pn')" in js and "act: 'bom-find-mpn'" in js and "Find a part for" in js


# ---- C12 / C13
def test_c12_raw_tool_text_becomes_plain_words():
    raw = "EasyEDA C2837: easyeda2kicad.py v1.0.1 -- [ERROR] package SMD is not one the tool generates"
    assert store.plain_library_issue(raw) == "no footprint could be made from the supplier's data"
    assert store.plain_library_issue("package 'SMD' is not one the tool generates; download the part's KiCad model once") == store.plain_library_issue(raw)
    assert store.plain_library_issue("pin names may overlap the body") == "pin names may overlap the body"
    labels = store.library_issue_labels({"issues": [raw]})
    assert labels == ["no footprint could be made from the supplier's data"]


def test_c12_part_panel_has_plain_sentence_action_and_details():
    js = _ui("js/views/pages.js")
    assert "lib-find-another" in js and "<summary>details</summary>" in js and "libPlainSentence" in js
    assert "onAct('lib-find-another'" in js


def test_c13_build_known_is_offline_and_generic(empty, monkeypatch):
    import partlib
    ok, why = partlib.build_known(empty, {"package": "0603"})
    assert ok and "0603" in why
    ok, why = partlib.build_known(empty, {"package": "SMD", "lcsc": "C123456"})
    assert ok is False and why.startswith("not known to build") and "SMD" in why
    d = partlib.library_dir(empty) / "easyeda" / "C123456"
    d.mkdir(parents=True)
    (d / "lib.kicad_sym").write_text("x", encoding="utf-8")
    ok, why = partlib.build_known(empty, {"package": "SMD", "lcsc": "C123456"})
    assert ok and "downloaded before" in why


def test_c13_swap_card_says_whether_it_builds(empty):
    store.propose_bom(empty, "J3", {"refs": ["J3"], "value": "microSD", "package": "0603", "mpn": "OLD"}, new=True)
    for p in store.proposals(empty):
        store.decide(empty, p["id"], "approved")
    rec = store.propose_bom(empty, "J3", {"mpn": "TF-01A", "package": "SMD"})
    assert rec["build_known"] is False and rec["build_note"].startswith("Not known to build")


# ---- C11: Build library with no project creates it and goes on
def test_c11_build_library_creates_the_project_when_none_is_linked():
    js = _ui("js/views/pages.js")
    h = js[js.index("onAct('libbuild'"):js.index("onAct('libprepare'")]
    assert "libNoProject()" in h and "altiumCreateRun(null, true)" in h
    assert "async function altiumCreateRun(el, resume)" in js and "if (resume && ALTIUM_DATA" in js


# ---- C41 / C43
def test_c41_one_jlc_zip_holds_gerbers_drill_bom_cpl(empty, monkeypatch):
    import jlc_upload
    import workspace
    exports = workspace.project_dir(empty) / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    name = workspace.safe_name(empty)
    with zipfile.ZipFile(exports / f"{name}_gerbers.zip", "w") as z:
        z.writestr("a.GTL", "G")
        z.writestr("a.TXT", "D")
    (exports / f"{name}_BOM_jlc.csv").write_text("Comment,Designator\n", encoding="utf-8")
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: {"files": [{"name": "a.GTL"}, {"name": "a.TXT"}], "missing": []})
    res = jlc_upload.order_package(empty)
    with zipfile.ZipFile(exports / res["order_zip"]) as z:
        names = z.namelist()
    assert "a.GTL" in names and "a.TXT" in names and f"{name}_BOM_jlc.csv" in names
    assert res["missing_assembly"] == ["CPL"]                # said, never silently left out


def test_c41_outputs_offers_one_download_and_the_server_route_exists():
    js = _ui("js/views/outputs.js")
    assert "Download for JLC (zip)" in js and "onAct('jlc-order-zip'" in js and "/api/jlc/order-zip" in js
    assert '"/api/jlc/order-zip"' in (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")


def test_c43_dfm_step_one_gives_feedback():
    # the DFM page makes the zip itself (act jlc-order-zip), so there is no hand-off highlight to Outputs
    assert "act: 'jlc-order-zip'" in _ui("js/views/checks.js")
    assert "hl: 'out-zip'" not in _ui("js/views/checks.js")


# ---- C42 / C7 / C15
def test_c42_pins_chip_lists_each_part_and_opens_from_the_header():
    js = _ui("js/views/pins.js")
    assert "pins-rows" in js and "act: 'confirm-pins', line: x.id" in js
    assert "nowChip('bom:pins', 'bom'" in js                                       # the chip answers the Now item: kit.js gives it data-now, shell.js naOpenNow opens it
    assert "naOpenNow(d.to, d.nowid)" in _ui("js/shell.js") and 'data-now="${kesc(nid)}"' in _ui("js/kit.js")


def test_c7_c15_approve_buttons_come_first_and_stay_in_view():
    bom = _ui("js/views/bom.js")
    assert "${propActsHTML(rest.map(p => p.id), true)}${propListHTML(rest)}" in bom
    assert ".bom-pend .prop-acts{position:sticky" in _ui("styles/base.css")
