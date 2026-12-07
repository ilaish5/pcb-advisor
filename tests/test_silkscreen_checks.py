"""Tests for offline silkscreen readability, ambiguity, body-overlap and open-via checks.

Ported from altium-mcp (MIT), server/silkscreen.py & server/tests/test_silkscreen.py
(commit c0f86da).
"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from altium.ole import AltiumReadError, open_doc, stream  # noqa: E402
from altium import pcbdoc  # noqa: E402
from altium.pcbdoc import parse_texts, read_pcbdoc  # noqa: E402
from checks import board  # noqa: E402
from checks.silkscreen import check_silkscreen, ink_box, text_ink_box  # noqa: E402

FIXTURES = REPO / "tests" / "fixtures" / "altium"


def _resistor(ref, x, y, side="T", pads_horiz=True, body=None):
    layer_c = "TOP" if side == "T" else "BOTTOM"
    layer_p = 1 if side == "T" else 32
    if pads_horiz:
        pads = [
            {"ref": ref, "name": "1", "layer": layer_p, "x_mm": x - 0.5, "y_mm": y, "sx_mm": 0.6, "sy_mm": 0.6, "rot": 0.0},
            {"ref": ref, "name": "2", "layer": layer_p, "x_mm": x + 0.5, "y_mm": y, "sx_mm": 0.6, "sy_mm": 0.6, "rot": 0.0},
        ]
    else:
        pads = [
            {"ref": ref, "name": "1", "layer": layer_p, "x_mm": x, "y_mm": y - 0.5, "sx_mm": 0.6, "sy_mm": 0.6, "rot": 0.0},
            {"ref": ref, "name": "2", "layer": layer_p, "x_mm": x, "y_mm": y + 0.5, "sx_mm": 0.6, "sy_mm": 0.6, "rot": 0.0},
        ]
    comp = {"ref": ref, "layer": layer_c, "x_mm": x, "y_mm": y, "rotation": 0.0}
    if body is not None:
        comp["body_bbox_mm"] = body
    return comp, pads


def _text(text, box, side="T", rot=0.0, stroke=0.2, truetype=False, kind="designator", ref=None, height=1.0):
    return {
        "layer": 33 if side == "T" else 34,
        "text": text,
        "ref": ref if ref is not None else (text if kind == "designator" else None),
        "text_box_mm": list(box),
        "rotation": rot,
        "stroke_mm": stroke,
        "truetype": truetype,
        "height_mm": height,
        "kind": kind,
        "mirrored": side == "B",
    }


def _ids(findings, id_=None):
    return [f for f in findings if id_ is None or f["id"] == id_]


# ---- Stroke ink box ---------------------------------------------------------------------------

def test_ink_box_shrinks_stroke_text_and_keeps_truetype():
    # Stroke box 2.0 x 1.0 mm with 0.2 mm stroke shrinks by 0.1 mm on every side -> 1.8 x 0.8 mm
    assert ink_box((0.0, 0.0, 2.0, 1.0), 0.2, truetype=False) == (0.1, 0.1, 1.9, 0.9)
    # TrueType boxes are kept conservative (no shrink)
    assert ink_box((0.0, 0.0, 2.0, 1.0), 0.2, truetype=True) == (0.0, 0.0, 2.0, 1.0)
    # Degenerate tiny box does not invert
    assert ink_box((0.0, 0.0, 0.1, 0.1), 0.2, truetype=False) == (0.0, 0.0, 0.1, 0.1)


def test_text_ink_box_uses_cached_altium_dimensions_and_mirrored_bottom_rotation():
    # Cached Altium box (width=2.0, height=1.2, stroke=0.2) on Bottom Overlay rotated 270 deg, mirrored:
    # mirror sends [0, 2] -> [-2, 0]; rotate 270 CCW sends (u', v') -> (v', -u'), so x in [10, 11.2], y in [20, 22]
    # ink_box trims 0.1 on every side -> (10.1, 20.1, 11.1, 21.9)
    t = {
        "layer": 34, "text": "R1", "x_mm": 10.0, "y_mm": 20.0,
        "box_w_mm": 2.0, "box_h_mm": 1.2, "stroke_mm": 0.2,
        "rotation": 270.0, "mirrored": True, "truetype": False, "kind": "designator",
    }
    rect, src = text_ink_box(t)
    assert src == "cached"
    assert [round(v, 3) for v in rect] == [10.1, 20.1, 11.1, 21.9]


# ---- Bottom-side and top-side readable rotations ----------------------------------------------

def test_bottom_and_top_text_rotations():
    c_top, p_top = _resistor("R1", 10.0, 10.0, side="T")
    c_bot, p_bot = _resistor("R2", 20.0, 10.0, side="B")

    # Top: 0 and 90 are readable; 180 and 270 are flagged as notices
    for ok_rot in (0.0, 90.0):
        doc = {"components": [c_top], "pads": p_top, "texts": [_text("R1", (9.0, 11.0, 11.0, 12.0), side="T", rot=ok_rot)]}
        assert _ids(check_silkscreen(doc), "silk_unreadable_rotation") == []

    for bad_rot in (180.0, 270.0, 45.0):
        doc = {"components": [c_top], "pads": p_top, "texts": [_text("R1", (9.0, 11.0, 11.0, 12.0), side="T", rot=bad_rot)]}
        got = _ids(check_silkscreen(doc), "silk_unreadable_rotation")
        assert len(got) == 1 and got[0]["severity"] == "info" and got[0]["refs"] == ["R1"]

    # Bottom: 0 and 270 are readable (bottom text is mirrored then rotated CCW); 90 and 180 are flagged
    for ok_rot in (0.0, 270.0):
        doc = {"components": [c_bot], "pads": p_bot, "texts": [_text("R2", (19.0, 11.0, 21.0, 12.0), side="B", rot=ok_rot)]}
        assert _ids(check_silkscreen(doc), "silk_unreadable_rotation") == []

    for bad_rot in (90.0, 180.0):
        doc = {"components": [c_bot], "pads": p_bot, "texts": [_text("R2", (19.0, 11.0, 21.0, 12.0), side="B", rot=bad_rot)]}
        got = _ids(check_silkscreen(doc), "silk_unreadable_rotation")
        assert len(got) == 1 and got[0]["severity"] == "info" and "0° or 270°" in got[0]["message"]

    # Non-designator free text (e.g. pin numbers '1', '2', '39', '40') is never flagged for rotation
    free_texts = [
        _text(pin, (9.0 + i, 11.0, 9.6 + i, 11.8), side="T", rot=180.0, kind="text", ref="J4")
        for i, pin in enumerate(("1", "2", "39", "40"))
    ]
    doc_free = {"components": [c_top], "pads": p_top, "texts": free_texts}
    assert _ids(check_silkscreen(doc_free), "silk_unreadable_rotation") == []
    assert _ids(check_silkscreen(doc_free), "silk_rotation_not_determined") == []


# ---- Skeleton ambiguity -----------------------------------------------------------------------

def test_skeleton_ambiguity_elimination_and_alignment():
    r1_c, r1_p = _resistor("R1", 10.0, 10.0)
    r2_c, r2_p = _resistor("R2", 13.0, 10.0)

    # R1's label sits right above R2 -> reads as R2's label
    doc = {
        "components": [r1_c, r2_c],
        "pads": r1_p + r2_p,
        "texts": [_text("R1", (12.0, 11.0, 14.0, 12.0), side="T", rot=0.0)],
    }
    got = _ids(check_silkscreen(doc), "silk_ambiguous_designator")
    assert len(got) == 1 and got[0]["severity"] == "info" and got[0]["refs"] == ["R1", "R2"]
    assert "reads as R2's label" in got[0]["message"]

    # Elimination: R1's label sits close to R1 (gap <= FAR_GAP_MM) and within ambiguity band of R2:
    # without R2's own label it is ambiguous, with R2's own label even closer to R2 it clears.
    doc_ambig = {
        "components": [r1_c, r2_c],
        "pads": r1_p + r2_p,
        "texts": [_text("R1", (10.7, 10.45, 12.3, 11.15), side="T", rot=0.0, stroke=0.0)],
    }
    assert len(_ids(check_silkscreen(doc_ambig), "silk_ambiguous_designator")) == 1
    doc_elim = {
        "components": [r1_c, r2_c],
        "pads": r1_p + r2_p,
        "texts": [
            _text("R1", (10.7, 10.45, 12.3, 11.15), side="T", rot=0.0, stroke=0.0),
            _text("R2", (12.2, 10.35, 13.8, 10.95), side="T", rot=0.0, stroke=0.0),
        ],
    }
    assert _ids(check_silkscreen(doc_elim), "silk_ambiguous_designator") == []

    # In-line alignment: label at (10.0, 11.5) is directly in line with R1 (x in [9.2, 10.8])
    # and NOT in line with R3 (x in [10.9, 12.5], y in [12.0, 12.6]), even though R3 is closer.
    r3_c, r3_p = _resistor("R3", 11.7, 12.3)
    doc_align = {
        "components": [r1_c, r3_c],
        "pads": r1_p + r3_p,
        "texts": [_text("R1", (9.5, 11.1, 10.5, 11.9), side="T", rot=0.0)],
    }
    assert _ids(check_silkscreen(doc_align), "silk_ambiguous_designator") == []

    # Large part (11 x 18 mm) whose label sits 1 mm above its own edge next to a distant neighbour:
    # skeleton distance to neighbour is smaller (7.3 vs 8.2 mm) only because the big IC's skeleton
    # is deeply recessed, while actual boundary distance is clearly closer to UI1 (1.9 vs 2.8 mm) -> clean.
    ui1 = {"ref": "UI1", "layer": "TOP", "x_mm": 95.7, "y_mm": 137.0, "outline_bbox_mm": [90.2, 127.9, 101.2, 146.2]}
    rly1 = {"ref": "RLY1", "layer": "TOP", "x_mm": 85.0, "y_mm": 150.0, "outline_bbox_mm": [80.4, 137.1, 89.5, 163.6]}
    doc_big = {
        "components": [ui1, rly1],
        "pads": [],
        "texts": [_text("UI1", (90.5, 147.2, 94.1, 149.0), side="T", rot=0.0, stroke=0.0)],
    }
    assert _ids(check_silkscreen(doc_big), "silk_ambiguous_designator") == []

    # When a same-type neighbour is eliminated by its own closer label, it must not fall through
    # to the cross-type branch and fire anyway.
    d1_c = {"ref": "DI1", "layer": "TOP", "x_mm": 208.0, "y_mm": 30.0, "outline_bbox_mm": [207.0, 26.0, 208.9, 34.6]}
    d2_c = {"ref": "DI2", "layer": "TOP", "x_mm": 205.3, "y_mm": 30.0, "outline_bbox_mm": [204.4, 26.0, 206.3, 34.6]}
    doc_no_fallthrough = {
        "components": [d1_c, d2_c],
        "pads": [],
        "texts": [
            _text("DI1", (207.1, 35.6, 209.1, 37.4), side="T", rot=0.0, stroke=0.0),
            _text("DI2", (204.7, 35.6, 208.7, 37.4), side="T", rot=0.0, stroke=0.0),
        ],
    }
    assert _ids(check_silkscreen(doc_no_fallthrough), "silk_ambiguous_designator") == []

    # A label genuinely far from its own part and closer to another part IS flagged
    doc_far = {
        "components": [r1_c, {"ref": "C1", "layer": "TOP", "x_mm": 15.0, "y_mm": 10.0, "outline_bbox_mm": [14.2, 9.7, 15.8, 10.3]}],
        "pads": r1_p,
        "texts": [_text("R1", (14.2, 11.0, 15.8, 12.0), side="T", rot=0.0, stroke=0.0)],
    }
    got_far = _ids(check_silkscreen(doc_far), "silk_ambiguous_designator")
    assert len(got_far) == 1 and got_far[0]["refs"] == ["R1", "C1"]


# ---- Body overlap (>25%) & SOM exemption ------------------------------------------------------

def test_body_overlap_over_25_percent_and_som_exemption():
    r1_c, r1_p = _resistor("R1", 10.0, 10.0, body=[9.2, 9.5, 10.8, 10.5])
    u2_c = {"ref": "U2", "layer": "TOP", "x_mm": 15.0, "y_mm": 10.0, "body_bbox_mm": [13.0, 8.0, 17.0, 12.0]}

    # 1. Text centred on its own part -> hidden after assembly
    doc_own = {"components": [r1_c], "pads": r1_p, "texts": [_text("R1", (9.2, 9.6, 10.8, 10.4), stroke=0.0)]}
    got = _ids(check_silkscreen(doc_own), "silk_over_body")
    assert len(got) == 1 and got[0]["severity"] == "info" and "hidden after assembly" in got[0]["message"]

    # 2. Text >25% over another part U2
    doc_other = {"components": [r1_c, u2_c], "pads": r1_p, "texts": [_text("R1", (12.5, 9.5, 14.5, 10.5), stroke=0.0)]}
    got_other = _ids(check_silkscreen(doc_other), "silk_over_body")
    assert len(got_other) == 1 and got_other[0]["refs"] == ["R1", "U2"] and "over part U2" in got_other[0]["message"]

    # 3. Stroke ink_box keeps <=25% overlap clean: raw box overlaps U2 by 0.6/2.0 = 30%,
    #    but with 0.4 mm stroke (0.2 mm trim each side), ink box [11.6, 9.7, 13.2, 10.3] overlaps U2 [13.0..17.0]
    #    by only 0.2/1.6 = 12.5% <= 25% -> no notice!
    doc_stroke = {"components": [r1_c, u2_c], "pads": r1_p, "texts": [_text("R1", (11.4, 9.5, 13.4, 10.5), stroke=0.4)]}
    assert _ids(check_silkscreen(doc_stroke), "silk_over_body") == []

    # 4. SOM exemption: R1 sits completely under module U9's body -> R1's label above R1 is NOT flagged for U9
    som_c = {"ref": "U9", "layer": "TOP", "x_mm": 10.0, "y_mm": 10.0, "body_bbox_mm": [5.0, 5.0, 15.0, 15.0]}
    doc_som = {
        "components": [r1_c, som_c],
        "pads": r1_p,
        "texts": [_text("R1", (9.2, 11.0, 10.8, 11.8), stroke=0.0)],
    }
    assert _ids(check_silkscreen(doc_som), "silk_over_body") == []


# ---- Untented vias under silk (with fail-closed tenting) --------------------------------------

def test_untented_and_undetermined_vias_under_silk():
    r1_c, r1_p = _resistor("R1", 10.0, 10.0)
    # Text ink box with stroke=0.2 on raw (9.0, 11.0, 11.0, 12.0) is (9.1, 11.1, 10.9, 11.9)
    lbl = _text("R1", (9.0, 11.0, 11.0, 12.0), stroke=0.2)

    # 1. Confirmed untented via under ink box -> notice
    via_open = {"x_mm": 10.0, "y_mm": 11.5, "dia_mm": 0.6, "from_layer": 1, "to_layer": 32, "tented_top": False}
    got = _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_open]}), "silk_over_open_via")
    assert len(got) == 1 and got[0]["severity"] == "info" and "open (untented) via" in got[0]["message"]

    # 2. Tented via under ink box -> clean
    via_tented = {"x_mm": 10.0, "y_mm": 11.5, "dia_mm": 0.6, "from_layer": 1, "to_layer": 32, "tented_top": True}
    assert _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_tented]}), "silk_over_open_via") == []

    # 3. Undetermined tenting without a board rule confirming untented -> dropped (no noise)
    via_unknown = {"x_mm": 10.0, "y_mm": 11.5, "dia_mm": 0.6, "from_layer": 1, "to_layer": 32}
    assert _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_unknown]}), "silk_over_open_via") == []

    # 3b. Board SolderMaskExpansion rule confirms untented vias on Top -> flagged (unless via is explicitly tented)
    untented_rule = [{"RULEKIND": "SolderMaskExpansion", "ENABLED": "TRUE", "EXPANSION": "4mil", "ISTENTINGTOP": "FALSE"}]
    got_rule = _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_unknown], "rules": untented_rule}), "silk_over_open_via")
    assert len(got_rule) == 1 and "open (untented) via" in got_rule[0]["message"]
    assert _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_tented], "rules": untented_rule}), "silk_over_open_via") == []

    # 4. Stroke ink_box trim prevents false positive when only the outer half-stroke margin touches a via:
    #    ink box top is 11.9; via of dia 0.4 (radius 0.2) at y=12.15 is 0.25 > 0.2 from ink box,
    #    even though it is 0.15 < 0.2 from the raw Altium box (top 12.0).
    via_margin = {"x_mm": 10.0, "y_mm": 12.15, "dia_mm": 0.4, "from_layer": 1, "to_layer": 32, "tented_top": False}
    assert _ids(check_silkscreen({"components": [r1_c], "pads": r1_p, "texts": [lbl], "vias": [via_margin]}), "silk_over_open_via") == []


# ---- Fail-closed & board integration ----------------------------------------------------------

def test_fail_closed_on_unreadable_texts_or_missing_dimensions():
    # missing key, explicit None, or non-list -> explicit "not read" notice
    for bad_doc in ({}, {"texts": None}, {"texts": "corrupt"}, {"texts": [123]}):
        got = check_silkscreen(bad_doc)
        assert len(got) == 1 and got[0]["id"] == "silk_not_read" and "not read" in got[0]["message"], bad_doc

    # Text missing height/box and rotation -> explicit "not determined" notices
    got_bad = check_silkscreen({"texts": [{"layer": 33, "text": "R1", "kind": "designator", "x_mm": 5.0, "y_mm": 5.0}]})
    ids_found = {f["id"] for f in got_bad}
    assert ids_found == {"silk_rotation_not_determined", "silk_box_not_determined"}
    assert all(f["severity"] == "info" and "not determined" in f["message"] for f in got_bad)


def test_parse_texts_strict_and_read_pcbdoc_fail_closed_on_missing_empty_truncated_or_corrupt(monkeypatch):
    with open_doc(FIXTURES / "finished-board.PcbDoc") as ole:
        valid_blob = stream(ole, "Texts6/Data")

    # Strict mode rejects missing, empty, garbage, partial/truncated, and trailing-byte streams
    assert parse_texts(None, strict=True) is None
    assert parse_texts(b"", strict=True) is None
    assert parse_texts(b"\x01\x02\x03\x04\x05corrupt", strict=True) is None
    assert parse_texts(valid_blob[: len(valid_blob) // 2], strict=True) is None
    assert parse_texts(valid_blob + b"\x05\x01", strict=True) is None
    assert parse_texts(valid_blob + b"\x09\x00\x00\x00\x00", strict=True) is None

    # Empty Texts6/Data on a real PcbDoc fixture -> texts is None -> silk_not_read
    fresh_doc = read_pcbdoc(FIXTURES / "fresh-4layer.PcbDoc")
    assert fresh_doc["texts"] is None
    fresh_res = check_silkscreen(fresh_doc)
    assert len(fresh_res) == 1 and fresh_res[0]["id"] == "silk_not_read"

    # Missing, truncated, or corrupt Texts6/Data through read_pcbdoc -> texts is None -> silk_not_read
    real_stream = pcbdoc.stream
    for mode in ("missing", "empty", "truncated", "corrupt"):
        def fake_stream(ole, name, _mode=mode):
            if name == "Texts6/Data":
                if _mode == "missing":
                    raise AltiumReadError("test.PcbDoc", "missing stream Texts6/Data")
                if _mode == "empty":
                    return b""
                if _mode == "truncated":
                    return valid_blob[:500]
                return valid_blob + b"\xff\xfe\xfd"
            return real_stream(ole, name)

        monkeypatch.setattr(pcbdoc, "stream", fake_stream)
        doc = read_pcbdoc(FIXTURES / "finished-board.PcbDoc")
        assert doc["texts"] is None, mode
        got = check_silkscreen(doc)
        assert len(got) == 1 and got[0]["id"] == "silk_not_read" and "not read" in got[0]["message"], mode


def test_real_pcbdoc_parses_stroke_and_surfaces_silk_notices_only():
    doc = read_pcbdoc(FIXTURES / "finished-board.PcbDoc", geometry=True)
    des_texts = [t for t in doc["texts"] if t["kind"] == "designator"]
    assert des_texts and all(t["stroke_mm"] is not None and t["stroke_mm"] > 0 for t in des_texts)
    assert any(t["ref"] == "Reg5" for t in des_texts)

    res = board.check_board(FIXTURES / "finished-board.PcbDoc")
    new_silk_ids = {
        "silk_not_read",
        "silk_rotation_not_determined",
        "silk_unreadable_rotation",
        "silk_box_not_determined",
        "silk_ambiguous_designator",
        "silk_over_body",
        "silk_over_open_via",
    }
    silk_findings = [f for f in res["findings"] if f["id"] in new_silk_ids]
    assert silk_findings
    # Every new silkscreen finding is strictly a non-blocking notice ("info")
    assert all(f["severity"] == "info" for f in silk_findings)
    # Reg5, DI1, DI2 on finished-board.PcbDoc are rotated 270 deg on Top Overlay -> caught;
    # non-designator pin-number free text ('1', '2', '39', '40') on J4 is NOT flagged.
    rot_findings = _ids(silk_findings, "silk_unreadable_rotation")
    assert {r for f in rot_findings for r in f["refs"]} == {"Reg5", "DI1", "DI2"}
    # P32 (A47): the via records now carry their tent bits. finished-board.PcbDoc has 43 vias, none tented (bits clear, its only
    # SolderMaskExpansion rule 'All' does not tent), so ink over a via mask opening is a confirmed open via: a notice, never a blocker.
    open_via = _ids(silk_findings, "silk_over_open_via")
    assert {r for f in open_via for r in f["refs"]} == {"RL1", "Rst1", "J4"}
    assert all(f["severity"] == "info" for f in open_via)
    # Big-part skeleton artifacts (UI1 on finished-board; UI1/UC1/RLY2 on rules-board) are not flagged
    ambig_fin = _ids(silk_findings, "silk_ambiguous_designator")
    assert not any(f["refs"][0] == "UI1" for f in ambig_fin)
    rules_doc = read_pcbdoc(FIXTURES / "rules-board.PcbDoc", geometry=True)
    ambig_rules = _ids(check_silkscreen(rules_doc), "silk_ambiguous_designator")
    assert not any(f["refs"][0] in ("UI1", "UC1", "RLY2", "DI2") for f in ambig_rules)
