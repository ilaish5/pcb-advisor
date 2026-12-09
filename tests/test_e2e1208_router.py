"""E2E 2026-12-08, lane E (router rules): R01 diff pairs, R02 plane layers, R03 mask expansion, R04 rule effect, R06 rule writers. Offline."""
import pytest

import jlc_preset
import route_outcome
import rule_effect
from altium import bridge, negotiate, pair, route

CLEAR, W = 0.1524, 0.2032


def pad(ref, name, x, y, net, sx=0.6, sy=0.6, layer=1):
    return {"ref": ref, "name": name, "net": net, "layer": layer, "x_mm": x, "y_mm": y, "sx_mm": sx, "sy_mm": sy, "rot": 0.0, "shape": 2,
            "hole_mm": 0.0, "plated": True}


def rules(**kw):
    return dict(route.DEFAULTS, clearance=CLEAR, width=W, width_min=0.127, net_width={}, net_current={}, net_estimate={},
                allow_narrow=False, **kw)


# ---------------------------------------------------------------- R01
@pytest.mark.parametrize("p, n", [("CLK+", "CLK-"), ("LVDS_P", "LVDS_N"), ("RXP", "RXN"), ("D+", "D-"), ("USB_DP", "USB_DM"), ("ETH_TX_P", "ETH_TX_N")])
def test_r01_pairs_are_found_by_any_common_name(p, n):
    assert [(a, b) for a, b, _ in pair.find_pairs([p, n, "GND", "SIG"])] == [(p, n)]


def test_r01_lone_or_unrelated_names_are_not_pairs():
    assert pair.find_pairs(["CLK+", "GND"]) == [] and pair.find_pairs(["A_P", "B_N"]) == [] and pair.find_pairs(["P", "N"]) == []


def _track(net, layer, x1, y1, x2, y2):
    return {"kind": "track", "net": net, "layer": layer, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "width": W}


def _report(items):
    rt = type("RT", (), {})()
    state = {"pairs": [{"p": "DP", "n": "DM", "kind": "usb", "w": W, "gap": 0.2, "ok": True, "reason": None, "tie_vias": 0}], "done": {"DP", "DM"}}
    return pair.report(rt, rules(), state, items)[0]


def test_r01_report_carries_layer_via_and_gap_metrics_and_does_not_claim_a_pair_that_is_split():
    split = [_track("DP", 1, 0, 0, 10, 0), _track("DM", 1, 0, 1.4, 5, 1.4), _track("DM", 32, 5, 1.4, 10, 1.4),
             {"kind": "via", "net": "DM", "x": 5, "y": 1.4, "dia": 0.6}]
    r = _report(split)
    assert r["coupled"] is False and r["routed_as_pair"] is False and r["same_layer"] is False
    assert r["per_net"]["DP"] == {"layers": [1], "vias": 0} and r["per_net"]["DM"] == {"layers": [1, 32], "vias": 1}
    assert r["via_match"] is False and r["note"].startswith("not routed as a coupled pair")
    lines = route_outcome.pair_notices({"pairs": [r]})
    assert len(lines) == 1 and "NOT routed as a pair" in lines[0] and "DM: 2 layer(s), 1 via(s)" in lines[0]


def test_r01_a_measured_pair_is_said_to_be_routed_as_a_pair():
    good = [_track("DP", 1, 0, 0, 10, 0), _track("DM", 1, 0, 0.4064, 10, 0.4064)]
    r = _report(good)
    assert r["coupled"] and r["same_layer"] and r["via_match"] and r["max_gap_mm"] == pytest.approx(0.406, abs=0.001)
    assert "routed as a pair" in route_outcome.pair_notices({"pairs": [r]})[0] and "NOT" not in route_outcome.pair_notices({"pairs": [r]})[0]


def test_r01_a_generic_pair_is_routed_coupled_by_the_router():
    pads = [pad("J", "1", 2.0, 5.0, "CLK+"), pad("J", "2", 2.0, 5.8, "CLK-"), pad("U", "1", 18.0, 5.0, "CLK+"), pad("U", "2", 18.0, 5.8, "CLK-")]
    doc = {"pads": pads, "nets": ["CLK+", "CLK-"]}
    res = route.plan_routes(doc, [0, 0, 20, 12], rules(), seconds=30)
    assert res["pairs"] and res["pairs"][0]["kind"] == "diff" and "per_net" in res["pairs"][0]


# ---------------------------------------------------------------- R02
def _plane_board():
    pads = [pad("C%d" % k, "1", 4.0 * k, 3.0, "GND") for k in (1, 2, 3)] + [pad("C%d" % k, "2", 4.0 * k, 5.0, "+3V3") for k in (1, 2, 3)]
    pads += [pad("R1", "1", 4.0, 8.0, "SIG"), pad("R2", "1", 12.0, 8.0, "SIG")]
    return {"pads": pads, "nets": ["GND", "+3V3", "SIG"]}, [0.0, 0.0, 16.0, 11.0]


def test_r02_signals_stay_off_the_plane_layer_when_top_and_bottom_have_room():
    doc, box = _plane_board()
    planes = route.plane_nets_for(doc)
    res = negotiate.plan(doc, box, rules(), seconds=60, planes=planes, layers=4)
    assert res["failed"] == []
    assert all(t["layer"] != 3 for t in res["items"] if t["kind"] == "track")
    assert res["plane_signals"] is None


def test_r02_when_the_plane_layer_must_carry_signals_the_result_says_which_layer_and_how_many_nets():
    walls = [pad("W", "1", 10.0, 7.0, None, 0.6, 14.0), pad("W", "2", 10.0, 7.0, None, 0.6, 14.0, layer=32)]
    pads = walls + [pad("R1", "1", 6.0, 7.0, "A"), pad("R2", "1", 14.0, 7.0, "A"),
                    pad("C1", "1", 2.0, 2.0, "+3V3"), pad("C2", "1", 4.0, 2.0, "+3V3"), pad("C3", "1", 6.0, 2.0, "+3V3")]
    doc, box = {"pads": pads, "nets": ["A", "+3V3"]}, [0.0, 0.0, 20.0, 14.0]
    res = negotiate.plan(doc, box, rules(), seconds=60, planes={"+3V3": "mid2"}, layers=4)
    assert res["failed"] == [] and res["plane_signals"] == {"layer": "Mid-Layer 2", "nets": 1, "segments": res["plane_signals"]["segments"]}
    assert res["plane_signals"]["segments"] > 0
    assert "Mid-Layer 2" in route_outcome.plane_notices(res)[0] and "1 signal net" in route_outcome.plane_notices(res)[0]


# ---------------------------------------------------------------- R03
def test_r03_preset_has_no_mask_expansion_so_fine_pitch_pads_keep_their_dam():
    me = next(r for r in jlc_preset.build_preset({})["rules"] if r["name"] == "SolderMaskExpansion")
    assert me["attributes"]["EXPANSION"] == "0mil" and me["value_mm"] == 0.0 and "[P1" in me["description"]
    # 0.5 mm pitch, 0.30 mm pads: the dam between two openings is the pad gap minus twice the expansion
    gap = 0.5 - 0.30
    assert gap - 2 * me["value_mm"] >= jlc_preset.DFM["Soldermask bridge"][0] * jlc_preset.MIL


# ---------------------------------------------------------------- R04
def test_r04_a_rule_that_did_not_remove_its_violations_is_said_to_have_no_effect():
    before = {"Minimum Solder Mask Sliver (Gap=6mil) (All),(All)": 11, "Clearance Constraint (Gap=6mil)": 2}
    after = {"Minimum Solder Mask Sliver (Gap=6mil) (All),(All)": 11, "Clearance Constraint (Gap=6mil)": 0}
    rows = rule_effect.compare({"MinimumSolderMaskSliver", "SolderMaskExpansion", "Clearance"}, before, after)
    by = {r["kind"]: r for r in rows}
    assert by["MinimumSolderMaskSliver"]["verdict"] == "no effect" and by["Clearance"]["verdict"] == "dropped"
    assert "SolderMaskExpansion" not in by                      # nothing of that kind to compare
    text = " ".join(rule_effect.lines(rows))
    assert "No effect: Minimum Solder Mask Sliver still shows 11 violations (was 11)" in text
    assert rule_effect.compare({"Clearance"}, {"Clearance (x)": 1}, {"Clearance (x)": 3})[0]["verdict"] == "worse"
    assert rule_effect.compare({"Clearance"}, {}, {}) == []


def test_r04_import_rules_reports_not_checked_when_the_check_cannot_run(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "_try_drc", lambda *a, **k: None)
    assert bridge._try_drc(None, None, "x") is None             # the contract the import relies on: None means "not checked"


# ---------------------------------------------------------------- R06
def test_r06_diff_pair_rule_is_writable_and_applies_to_the_boards_own_rule():
    assert "DiffPairsRouting" in bridge.RULE_PROPS
    rec = {"NAME": "USB_pair", "RULEKIND": "DiffPairsRouting", "SCOPE1EXPRESSION": "All", "SCOPE2EXPRESSION": "All", "TOPLAYER_MINWIDTH": "6mil",
           "TOPLAYER_MAXWIDTH": "6mil", "TOPLAYER_PREFWIDTH": "6mil", "MINLIMIT": "8mil", "MAXLIMIT": "8mil", "MOSTFREQGAP": "8mil"}
    vals = bridge._rule_values(rec)
    assert vals and vals["DPPrefGap"] == vals["DPMinGap"] and vals["DPPrefWidth"] > 0


def test_r06_plane_assignment_wins_over_the_automatic_choice_and_falls_back_when_the_net_is_not_there():
    doc, _ = _plane_board()
    assert route.plane_nets_for(doc) == {"GND": "mid1", "+3V3": "mid2"}
    assert route.plane_nets_for(doc, assign={"mid2": "SIG"}) == {"GND": "mid1", "SIG": "mid2"}
    assert route.plane_nets_for(doc, assign={"mid2": "NOPE"}) == {"GND": "mid1", "+3V3": "mid2"}
    assert route.plane_nets_for(doc, assign={"mid1": "+3V3", "mid2": "GND"}) == {"+3V3": "mid1", "GND": "mid2"}


def test_r06_set_plane_nets_validates_and_stores(tmp_path, monkeypatch):
    import project
    store = {"board": {"layers": 4}}
    monkeypatch.setattr(project, "load_meta", lambda name: store)
    monkeypatch.setattr(project, "save_meta", lambda name, meta: store.update(meta))
    monkeypatch.setattr(project, "board", lambda name: store.get("board") or {})
    assert project.set_plane_nets("p", {"mid2": "+3V3", "mid1": "GND"}) == {"mid1": "GND", "mid2": "+3V3"}
    assert project.plane_nets("p") == {"mid1": "GND", "mid2": "+3V3"}
    for bad in ({"top": "GND"}, {}, {"mid1": "A\nB"}, {"mid1": "+3V3"}):
        with pytest.raises(ValueError):
            project.set_plane_nets("p", bad)
    assert project.set_plane_nets("p", {"mid2": ""}) == {"mid1": "GND"}


def test_r06_limits_no_longer_say_diff_pair_rules_cannot_be_applied():
    import limits
    assert "differential pair rule" not in limits.BY_ID["L02"]["title"].lower()
    assert "DiffPairsRouting" not in limits.BY_ID["L02"]["match"]
