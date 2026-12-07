"""A47: the saved vias' tent bits are read, an open via is reported from the file, the hits that come from open vias are counted (a track
ending at a via too), and the router keeps an open via's mask dam to an SMD pad."""
import pathlib
import struct

import pytest

from altium import pcbdoc, route
from checks import drc_origin

SLIVER = "Minimum Solder Mask Sliver (Gap=6mil) (All),(All): Minimum Solder Mask Sliver Constraint: (2.994mil < 6mil) Between Pad C11-1(1476.378mil,1581.496mil) on Top Layer And Via (1500mil,1606.299mil) from Top Layer to Bottom Layer [Top Solder] Mask Sliver [2.994mil]"
PADPAD = "Minimum Solder Mask Sliver (Gap=6mil) (All),(All): Minimum Solder Mask Sliver Constraint: (4mil < 6mil) Between Pad U1-1(1mil,1mil) on Top Layer And Pad U1-2(2mil,1mil) on Top Layer [Top Solder] Mask Sliver [4mil]"
SILK_VIA = "Silk To Solder Mask (Clearance=6mil) (All),(All): Silk To Solder Mask Clearance Constraint: (Collision < 6mil) Between Arc (1mil,1mil) on Top Overlay And Via (3mil,3mil) from Top Layer to Bottom Layer [Top Overlay] to [Top Solder] clearance [0mil]"
SILK_TRACK = "Silk To Solder Mask (Clearance=6mil) (All),(All): Silk To Solder Mask Clearance Constraint: (3.625mil < 6mil) Between Arc (1338.583mil,1761.811mil) on Top Overlay And Track (1350.394mil,1744.094mil)(1350.394mil,1767.716mil) on Top Layer [Top Overlay] to [Top Solder] clearance [3.625mil]"
VIA_AT_END = "Silk To Solder Mask (Clearance=6mil) (All),(All): Silk To Solder Mask Clearance Constraint: (Collision < 6mil) Between Arc (1338.583mil,1761.811mil) on Top Overlay And Via (1350.394mil,1767.716mil) from Top Layer to Bottom Layer [Top Overlay] to [Top Solder] clearance [0mil]"
SILK_TRACK_ELSEWHERE = SILK_TRACK.replace("1350.394mil,1744.094mil)(1350.394mil,1767.716mil", "900mil,900mil)(950mil,900mil")


def via_blob(flag_bytes):
    """A Vias6 stream: one record per flags byte (d[1]); layer byte, flags, 11 bytes, x y dia hole, from/to layer, padding."""
    out = b""
    for k, fl in enumerate(flag_bytes):
        d = bytearray(31)
        d[0], d[1], d[3:5] = 0x4A, fl, struct.pack("<H", 0xFFFF)
        d[13:29] = struct.pack("<4i", (1000 + k) * 10000, 2000 * 10000, 24 * 10000, 12 * 10000)
        d[29], d[30] = 1, 32
        out += b"\x03" + struct.pack("<I", len(d)) + bytes(d)
    return out


def test_parse_vias_reads_the_tent_bits():
    got = pcbdoc.parse_vias(via_blob([0x0C, 0x0C | pcbdoc.VIA_TENT_TOP | pcbdoc.VIA_TENT_BOTTOM, 0x0C | pcbdoc.VIA_TENT_BOTTOM, 0x08]), [])
    assert [(v["tented_top"], v["tented_bottom"]) for v in got] == [(False, False), (True, True), (False, True), (False, False)]


def mock_route(monkeypatch, tmp_path, res):
    import altium.bridge as bridge
    monkeypatch.setattr(bridge, "_linked", lambda p: tmp_path / "a.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: tmp_path / "a.PcbDoc")
    monkeypatch.setattr(bridge, "rules_missing", lambda p: [])
    monkeypatch.setattr(bridge.partlib, "converter_stale", lambda p: None)
    monkeypatch.setattr(bridge, "net_current_inputs", lambda p: {})
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: dict(res))
    monkeypatch.setattr(bridge, "_log", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "design_problems", lambda p: [])
    return bridge


BASE = {"routed": ["A"], "failed": [], "written": True, "restored": False, "problems": [], "summary": "1 net routed", "tracks": 1, "vias": 3,
        "backup": "", "drc_before": {}, "drc_after": {}, "widths": {}, "drills": [], "capability_warnings": [], "pour_warnings": []}


def test_route_pcb_adds_the_open_via_note_of_a_written_route(monkeypatch, tmp_path):
    note = drc_origin.open_via_note([SLIVER], 3, 4)
    bridge = mock_route(monkeypatch, tmp_path, dict(BASE, open_vias=3, vias_total=4, via_note=note))
    out = bridge.route_pcb("x")
    assert out["open_vias"] == 3 and out["vias_total"] == 4 and note in out["warnings"]
    out = mock_route(monkeypatch, tmp_path, dict(BASE, restored=True, open_vias=3, vias_total=4, via_note=note)).route_pcb("x")
    assert note not in out["warnings"]                                   # the board was put back: no claim about it
    assert not any("mask opening" in w for w in mock_route(monkeypatch, tmp_path, dict(BASE, open_vias=0, vias_total=4, via_note="")).route_pcb("x")["warnings"])


def test_open_via_info_counts_the_saved_board():
    vias = pcbdoc.parse_vias(via_blob([0x0C] * 3 + [0x0C | pcbdoc.VIA_TENT_TOP | pcbdoc.VIA_TENT_BOTTOM]), [])
    import altium.bridge as bridge
    got = bridge._open_via_info({"vias": vias, "rules": []}, [SLIVER])
    assert (got["open_vias"], got["vias_total"]) == (3, 4) and got["via_note"].startswith("Of the 4 vias in the saved board, 3 have a mask opening")
    assert bridge._open_via_info({"vias": vias[3:], "rules": []}, [SLIVER])["via_note"] == ""        # all tented: nothing to say
    assert bridge._open_via_info({"vias": [], "rules": []}, [SLIVER])["via_note"] == ""


def test_a_tenting_mask_rule_tents_vias_whose_own_bits_are_clear():
    vias = pcbdoc.parse_vias(via_blob([0x0C] * 2), [])
    rule = lambda top, bot: [{"RULEKIND": "SolderMaskExpansion", "ENABLED": "TRUE", "EXPANSION": "2mil", "ISTENTINGTOP": top, "ISTENTINGBOTTOM": bot}]  # noqa: E731
    assert drc_origin.open_via_count({"vias": vias, "rules": rule("TRUE", "TRUE")}) == (0, 2)
    assert drc_origin.open_via_count({"vias": vias, "rules": rule("TRUE", "FALSE")}) == (2, 2)       # the bottom is still open
    assert drc_origin.open_via_count({"vias": vias, "rules": rule("FALSE", "FALSE")}) == (2, 2)
    import altium.bridge as bridge
    assert bridge._open_via_info({"vias": vias, "rules": rule("TRUE", "TRUE")}, [SLIVER])["via_note"] == ""


def test_via_share_takes_the_via_positions_of_the_whole_report():
    rule_lines = [SILK_TRACK]                                            # one rule's lines: the via is named only in a sliver line
    assert drc_origin.via_share(rule_lines) == {"sliver": 0, "silk": 0}
    vias = drc_origin.via_positions([SLIVER, VIA_AT_END, SILK_TRACK])
    assert drc_origin.via_share(rule_lines, vias) == {"sliver": 0, "silk": 1}
    assert drc_origin.via_share([SLIVER, VIA_AT_END, SILK_TRACK]) == {"sliver": 1, "silk": 2}


def test_the_live_board_copy_reads_open():
    p = pathlib.Path("C:/Users/ilaish/pcb-fixwave-1207/reports/P32-files/live.PcbDoc")
    if not p.exists():
        pytest.skip("no copy of the live board here")
    vias = pcbdoc.read_pcbdoc(p)["vias"]
    assert len(vias) == 147 and not any(v["tented_top"] or v["tented_bottom"] for v in vias)


def test_via_share_counts_vias_and_tracks_that_end_at_a_via():
    s = drc_origin.via_share([SLIVER, PADPAD, SILK_VIA, SILK_TRACK, VIA_AT_END])
    assert s == {"sliver": 1, "silk": 3}                       # the track ends at the via of VIA_AT_END
    assert drc_origin.via_share([SILK_TRACK_ELSEWHERE, VIA_AT_END]) == {"sliver": 0, "silk": 1}
    assert drc_origin.via_share([PADPAD, SILK_TRACK]) == {"sliver": 0, "silk": 0}


def test_the_note_is_a_full_sentence_with_how_and_that_a_route_undoes_it():
    note = drc_origin.open_via_note([SLIVER, SILK_TRACK, VIA_AT_END], 3, 4)
    assert note[0].isupper() and "hit(s)" not in note and note.endswith(".")
    assert "1 mask sliver and 2 silk over mask" in note and "Find Similar Objects" in note and "0.2 mm" in note
    assert drc_origin.open_via_note([PADPAD], None, None) == "" and drc_origin.open_via_note([PADPAD], 2, 2).startswith("Of the 2 vias in the saved board, 2 have")


def rules_doc(**kw):
    rl = [{"RULEKIND": "Clearance", "GAP": "6mil", "ENABLED": "TRUE"}, {"RULEKIND": "SolderMaskExpansion", "EXPANSION": "2mil", "ENABLED": "TRUE"},
          {"RULEKIND": "MinimumSolderMaskSliver", "MINSOLDERMASKWIDTH": "6mil", "ENABLED": "TRUE"}]
    return {"rules": rl}


def test_the_router_keeps_an_open_vias_mask_dam_to_an_smd_pad():
    r = dict(route.rules_from_doc(rules_doc()), via_web=4 * 0.0254)     # the mechanics for an open via (the router itself draws none, A50)
    pad = {"ref": "C1", "name": "1", "net": "A", "layer": 1, "x_mm": 0.0, "y_mm": 0.0, "sx_mm": 1.0, "sy_mm": 1.0, "rot": 0.0, "shape": 2,
           "hole_mm": 0.0, "plated": True}
    doc = {"pads": [pad], "nets": ["A", "B"]}
    gap = 0.2                                                  # copper gap 7.9 mil: over the 6 mil clearance, under 10 mil (sliver rule + 2 x 2 mil)
    via = {"kind": "via", "net": "B", "x": 0.5 + gap + r["via_dia"] / 2, "y": 0.0, "dia": r["via_dia"], "hole": r["via_hole"]}
    box = [-5, -5, 5, 5]
    shapes = route.fixed_shapes(doc, r)
    assert route._violations(shapes, [via], r, box)
    assert not route._violations(shapes, [via], dict(r, via_web=0.0), box)
    assert route.rules_from_doc(rules_doc())["via_web"] == 0.0       # A50: sliver rule, no via tenting rule: router vias are tented, no dam to keep
    far = dict(via, x=via["x"] + 0.1)
    assert not route._violations(shapes, [far], r, box)


def test_the_negotiated_router_keeps_vias_off_the_mask_dam_of_an_smd_pad():
    from altium import negotiate
    pad = {"ref": "C1", "name": "1", "net": "A", "layer": 1, "x_mm": 10.0, "y_mm": 10.0, "sx_mm": 1.0, "sy_mm": 1.0, "rot": 0.0, "shape": 2,
           "hole_mm": 0.0, "plated": True}
    doc, box = {"pads": [pad, dict(pad, ref="C2", x_mm=14.0, net="A")], "nets": ["A"]}, [0.0, 0.0, 20.0, 20.0]
    probe = 10.5 + 0.2 + 0.3048                                 # a via whose copper is 0.2 mm (7.9 mil) from the pad: over the clearance, under the dam
    seen = {}
    for web in (0.0, 4 * 0.0254):
        r = dict(route.DEFAULTS, clearance=0.1524, width=0.2032, width_min=0.127, net_width={}, net_current={}, net_estimate={},
                 allow_narrow=False, via_dia=0.6096, via_hole=0.3048, via_web=web)
        neg = negotiate.Negotiator(doc, box, r, 0.1, 2, [0.2032], None)
        occ = neg.fix["via"][0][0]
        seen[web] = bool(occ[neg.idx(round(probe / 0.1), 100)])
    assert seen == {0.0: False, 4 * 0.0254: True}


def _mask(scope, prio, top, bot, exp="2mil", name=None):
    return {"RULEKIND": "SolderMaskExpansion", "ENABLED": "TRUE", "SCOPE1EXPRESSION": scope, "SCOPE2EXPRESSION": "All", "PRIORITY": str(prio),
            "EXPANSION": exp, "ISTENTINGTOP": top, "ISTENTINGBOTTOM": bot, "NAME": name or f"m{prio}"}


def test_a_via_rule_above_an_untented_all_rule_tents_the_vias():
    vias = pcbdoc.parse_vias(via_blob([0x0C] * 3), [])
    tented = [_mask("All", 2, "FALSE", "FALSE"), _mask("IsVia", 1, "TRUE", "TRUE")]
    assert drc_origin.open_via_count({"vias": vias, "rules": tented}) == (0, 3)
    below = [_mask("All", 1, "FALSE", "FALSE"), _mask("IsVia", 2, "TRUE", "TRUE")]              # the via rule loses to the All rule
    assert drc_origin.open_via_count({"vias": vias, "rules": below}) == (3, 3)
    only_all = [_mask("All", 1, "FALSE", "FALSE")]
    assert drc_origin.open_via_count({"vias": vias, "rules": only_all}) == (3, 3)
    pad_rule = [_mask("All", 2, "FALSE", "FALSE"), _mask("IsPad", 1, "TRUE", "TRUE")]            # a pad rule does not tent vias
    assert drc_origin.open_via_count({"vias": vias, "rules": pad_rule}) == (3, 3)


def test_a_better_rule_with_a_scope_not_understood_gives_no_claim():
    vias = pcbdoc.parse_vias(via_blob([0x0C] * 2), [])
    rules = [_mask("All", 2, "FALSE", "FALSE"), _mask("InNet('GND')", 1, "TRUE", "TRUE")]
    n, total = drc_origin.open_via_count({"vias": vias, "rules": rules})
    assert n is None and total == 2
    import altium.bridge as bridge
    assert bridge._open_via_info({"vias": vias, "rules": rules}, [SLIVER])["via_note"] == ""
    assert drc_origin.open_via_count({"vias": pcbdoc.parse_vias(via_blob([0x0C | pcbdoc.VIA_TENT_TOP | pcbdoc.VIA_TENT_BOTTOM]), []), "rules": rules})[0] == 0


def test_via_web_is_zero_for_router_vias_whatever_the_board_rules():
    base = rules_doc()["rules"]              # a sliver rule and no via tenting rule
    assert base and route.rules_from_doc({"rules": base})["via_web"] == 0.0
    bottom_smd = {"pads": [{"layer": 32, "x_mm": 1, "y_mm": 1, "hole_mm": 0.0}]}
    assert route.rules_from_doc(dict(bottom_smd, rules=base + [_mask("IsVia", 1, "TRUE", "FALSE")]))["via_web"] == 0.0
    assert route.rules_from_doc({"rules": base + [_mask("IsVia", 1, "TRUE", "TRUE")]})["via_web"] == 0.0


def test_the_preset_via_rule_sits_above_the_all_rule_and_can_be_turned_off():
    import rules as rules_mod
    fixture = pathlib.Path(__file__).parent / "fixtures" / "altium" / "rules-board.PcbDoc"
    preset = rules_mod.get_preset_rule_records({})
    via = [r for r in preset if r.get("NAME") == "SolderMaskExpansion_Via"]
    assert len(via) == 1 and via[0]["SCOPE1EXPRESSION"] == "IsVia" and via[0]["ISTENTINGTOP"] == "TRUE"
    recs = [r for r in rules_mod.board_rul_records(fixture, preset) if r.get("RULEKIND") == "SolderMaskExpansion"]
    v = next(r for r in recs if r["NAME"] == "SolderMaskExpansion_Via")
    others = [r for r in recs if r["SCOPE1EXPRESSION"] == "All"]
    assert others and all(int(v["PRIORITY"]) < int(r["PRIORITY"]) for r in others)
    off = rules_mod.board_rul_records(fixture, [r for r in preset if r.get("NAME") != "SolderMaskExpansion_Via"])
    assert not any(r.get("NAME") == "SolderMaskExpansion_Via" for r in off)
    import mask_rules
    assert mask_rules.via_tenting(recs)["top"] is True
    assert mask_rules.via_tenting(off) == {"top": False, "bottom": False}


def test_the_via_rule_description_says_the_tool_tents_its_own_vias():
    import rules as rules_mod
    txt = next(r["description"] for r in rules_mod.get_jlc_preset({}).get("rules", []) if r.get("name") == "SolderMaskExpansion_Via")
    assert "Turn this rule off to keep bare vias" not in txt and "Vias tented by rule" not in txt
    assert "The tool tents the vias it draws on both sides, whether this rule is on or off" in txt
    assert ".RUL" in txt and "top side of vias drawn by hand" in txt and "[P5]" in txt and "0.2 mm" in txt


def _plan_project(monkeypatch, tmp_path, board_rules, off=()):
    """rules_missing / rule_plan on a fake board holding `board_rules`; the preset is the real one (minus `off`)."""
    import altium.bridge as bridge
    import rules as rules_mod
    pcb = tmp_path / "a.PcbDoc"
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: pcb)
    monkeypatch.setattr(bridge, "_plan_records", lambda p, f: [r for r in rules_mod.get_preset_rule_records({}) if r["NAME"] not in off])
    monkeypatch.setattr(rules_mod, "read_pcbdoc", lambda f: {"rules": board_rules})
    return bridge


def _have_all_but_via(rules_mod):
    return [dict(r, RULEKIND=r["RULEKIND"]) for r in rules_mod.get_preset_rule_records({}) if r["NAME"] != "SolderMaskExpansion_Via"]


def test_the_via_rule_is_not_missing_and_not_skipped_with_a_hand_step(monkeypatch, tmp_path):
    import rules as rules_mod
    bridge = _plan_project(monkeypatch, tmp_path, _have_all_but_via(rules_mod))
    assert bridge.rules_missing("x") == []                    # route_pcb is not blocked by a rule the script cannot write
    todo, skipped = bridge.rule_plan("x", tmp_path / "a.PcbDoc")
    assert [r["NAME"] for r, _ in todo if r["NAME"] == "SolderMaskExpansion_Via"] == []
    assert not [s for s in skipped if s["name"] == "SolderMaskExpansion_Via" or ".RUL" in s["why"] or "tenting" in s["why"]]      # A50: no hand step
    # no other rule is dropped: on an empty board every other preset rule is planned (written or skipped), the via rule is not
    ours = {r["NAME"] for r in rules_mod.get_preset_rule_records({})}
    todo2, skipped2 = _plan_project(monkeypatch, tmp_path, []).rule_plan("x", tmp_path / "a.PcbDoc")
    assert {r["NAME"] for r, _ in todo2} | {s["name"] for s in skipped2} == ours - {"SolderMaskExpansion_Via"}


def test_a_board_with_an_untented_via_rule_skips_nothing_either(monkeypatch, tmp_path):
    import rules as rules_mod
    have = _have_all_but_via(rules_mod) + [r for r in rules_mod.get_preset_rule_records({}) if r["NAME"] == "SolderMaskExpansion_Via"]
    untented = [dict(r, ISTENTINGTOP="FALSE") if r["NAME"] == "SolderMaskExpansion_Via" else r for r in have]
    for rules in (have, untented):
        bridge = _plan_project(monkeypatch, tmp_path, rules)
        assert not [s for s in bridge.rule_plan("x", tmp_path / "a.PcbDoc")[1] if s["name"] == "SolderMaskExpansion_Via"]


def test_the_note_texts_say_the_tool_tents_its_vias():
    note = drc_origin.open_via_note([SLIVER], 3, 4)
    assert "The tool tents the vias it draws, on both sides" in note and "Find Similar Objects" in note and "route again, or tent them in Altium" in note
    assert "drawn by an earlier route or by hand, or were changed afterwards" in note and "were not drawn by the tool" not in note
    for old in (".RUL", "top side only", "cannot set tenting", "no hand work", "Tools > Import", "not yet checked", "SolderMaskExpansion_Via"):
        assert old not in note


def test_a_user_mask_rule_with_no_tenting_is_planned_never_dropped(monkeypatch, tmp_path):
    """A student's own Solder mask expansion rule (ISTENTINGTOP=FALSE) on a board that lacks it is written, and counted as missing."""
    import altium.bridge as bridge
    import rules as rules_mod
    mine = {"NAME": "My_Mask", "RULEKIND": "SolderMaskExpansion", "ENABLED": "TRUE", "EXPANSION": "3mil", "ISTENTINGTOP": "FALSE",
            "SCOPE1EXPRESSION": "All", "SCOPE2EXPRESSION": "All", "PRIORITY": "5"}
    pcb = tmp_path / "a.PcbDoc"
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: pcb)
    monkeypatch.setattr(bridge, "_plan_records", lambda p, f: [mine] + [r for r in rules_mod.get_preset_rule_records({}) if r["NAME"] == "SolderMaskExpansion_Via"])
    monkeypatch.setattr(rules_mod, "read_pcbdoc", lambda f: {"rules": []})
    todo, skipped = bridge.rule_plan("x", pcb)
    assert [r["NAME"] for r, _ in todo] == ["My_Mask"]                     # written by script
    assert not skipped                                                      # and the preset via rule gives no skipped line
    assert bridge.rules_missing("x") == ["My_Mask"]
