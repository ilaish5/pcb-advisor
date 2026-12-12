"""O2 fixes: the hole-to-copper line carries the footprint action in both popups and at the library stage; one board-size rule for the agent."""
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import partlib_convert as pc  # noqa: E402
from altium import bridge, layout  # noqa: E402
from checks import edge  # noqa: E402


def _pad(num, x, y, sx, sy, plated="1", hole=0, htype=0):
    return f"PAD|{num}|{x}|{y}|0|Multi-Layer|{plated}|{hole}|{htype}|0|0|{sx}|{sy}|1|"


def test_library_build_names_copper_close_to_an_unplated_hole():
    peg = _pad("", 0, 0, 0, 0, plated="0", hole=60)                # 60 mil peg, radius 30 mil
    near = _pad(1, 30 + 30 + 7, 0, 40, 40)                          # copper edge 17 mil = 0.43 mm... moved in below
    near = _pad(1, 30 + 20 + 5, 0, 40, 40)                          # edge at 35 mil, wall at 30 mil: 5 mil = 0.13 mm
    far = _pad(2, 300, 0, 40, 40)
    before = [peg, near, far]
    notes = pc.npth_notes(before)
    assert len(notes) == 1 and "pad 1" in notes[0] and "pad 2" not in notes[0] and "no hole was moved" in notes[0]
    assert pc.npth_notes([peg, far]) == [] and before == [peg, near, far]


def _doc(gap_mm):
    r = 1.0
    return {"pads": [{"ref": "J1", "x_mm": 0, "y_mm": 0, "hole_mm": 2 * r, "plated": False, "layer": "TOP", "sx_mm": 2 * r, "sy_mm": 2 * r},
                     {"ref": "J1", "x_mm": r + gap_mm + 0.5, "y_mm": 0, "hole_mm": 0, "plated": True, "layer": "TOP", "sx_mm": 1.0, "sy_mm": 1.0}],
            "tracks": [], "vias": [], "arcs": [], "fills": [], "regions": []}


def test_footprint_fix_only_when_the_footprints_own_pad_is_near(monkeypatch):
    monkeypatch.setattr(edge, "_COPPER", ("TOP", "BOTTOM"), raising=False)
    fixes = edge.footprint_fixes(_doc(0.19))
    assert list(fixes.values()) == [["J1"]] and list(fixes)[0] in edge.npth_findings(_doc(0.19))
    assert edge.footprint_fixes(_doc(0.5)) == {}
    other = _doc(0.19)
    other["pads"][1]["ref"] = "J2"          # another footprint's copper: routing/placement, not this library footprint
    assert edge.footprint_fixes(other) == {}


def test_both_popups_get_the_map_and_one_renderer():
    import re
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    assert "function pvWarnLi(w, fix)" in js and "Ask the agent to fix this footprint" in js
    assert js.count("fix: r.warning_fix") == 2 and "<li>${esc(w)}</li>" not in js
    assert len(re.findall(r"pvWarnLi\(w, n\.fix\)", js)) >= 3
    assert 'res["warning_fix"] = edge.fixes(pcb)' in (ROOT / "scripts/board_results.py").read_text(encoding="utf-8")
    assert 'res["warning_fix"] = edge.fixes(pcb)' in (ROOT / "scripts/altium/bridge.py").read_text(encoding="utf-8")


PARTS = [{"ref": f"U{i}", "footprint": "QFN-48", "package": "QFN-48"} for i in range(1, 5)] + \
        [{"ref": f"C{i}", "footprint": "0603", "package": "0603"} for i in range(1, 40)]


def test_a_recommended_size_gets_no_try_bigger():
    fit = layout.board_fit(PARTS, (25, 25))
    assert fit and (fit["tight"] or fit["soft"])
    rec = layout.recommend_size(fit["area"], (25, 25))
    again = layout.board_fit(PARTS, rec)
    assert not again["tight"] and not again["soft"] and layout.fit_text(again, rec) == "" and not again["suggest"]
    assert again["area"] <= layout.TARGET_FILL * rec[0] * rec[1]
    assert math.isclose(again["area"], fit["area"])


def test_agent_gets_the_system_number(monkeypatch):
    monkeypatch.setattr(bridge, "_fit_inputs", lambda project: (PARTS, {}))
    monkeypatch.setattr(bridge, "_board_size", lambda project: (25.0, 25.0))
    adv = bridge.board_size_advice("x")
    fit = layout.board_fit(PARTS, (25, 25))
    assert adv["recommended_mm"] == list(layout.recommend_size(fit["area"], (25, 25))) and adv["board_mm"] == [25.0, 25.0]
    monkeypatch.setattr(bridge, "_board_size", lambda project: None)
    sq = bridge.board_size_advice("x")["recommended_mm"]
    assert sq[0] == sq[1] and sq[0] * sq[1] * layout.TARGET_FILL >= fit["area"]
    monkeypatch.setattr(bridge, "_board_size", lambda project: tuple(adv["recommended_mm"]))
    assert bridge.board_size_advice("x")["recommended_mm"] is None
    import agent
    monkeypatch.setattr(bridge, "_board_size", lambda project: (25.0, 25.0))
    assert "board_size_advice" in agent._summary({"project": "x", "bom": []})
    text = (ROOT / "runtime/AGENTS.md").read_text(encoding="utf-8")
    assert "board_size_advice.recommended_mm" in text and "never your own estimate" in text
