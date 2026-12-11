"""W20: Place (replace) twice from the same board and BOM must give the same board, and the cap warnings of the two runs name the
same target. Cause found: place_on handed the planner the records of the board on the table (previous), so run 2 started from run 1's
caps and drifted (P30). Inputs here: the real-board fixture and the synthetic STM32 board; nothing board-specific."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/scripts")
sys.path.insert(0, ROOT + "/tests")

from altium import bridge, layout  # noqa: E402
import altium.pcbdoc as pcbdoc  # noqa: E402
import stm32_board_fixture as F  # noqa: E402
from w20_helpers import doc_of_plan  # noqa: E402

PROBE = os.path.join(ROOT, "tests", "w20_probe.py")


def _run(which, seed, tmp_path):
    out = tmp_path / (which + seed + ".json")
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = seed
    r = subprocess.run([sys.executable, PROBE, which, str(out)], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]
    return json.loads(out.read_text())


@pytest.mark.parametrize("which", ["stm", "real"])
def test_plan_is_the_same_in_two_processes_with_different_hash_seeds(which, tmp_path):
    a, b = _run(which, "1", tmp_path), _run(which, "4242", tmp_path)
    assert a["places"] == b["places"]
    assert a["warnings"] == b["warnings"]


def _place_on_plan(tmp_path, monkeypatch, board):
    """The plan place_on hands to the writer when it replaces the board `board` (the PcbDoc dict read back), and the planner's kwargs."""
    parts = F.build_parts()
    lib, pcb = tmp_path / "L.PcbLib", tmp_path / "B.PcbDoc"
    lib.write_bytes(b"x")
    pcb.write_bytes(b"pcb")
    mil = 1 / 0.0254
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": list(F.FPS.values())})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: None)
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: board)
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    box = "box_mil=0,0,%d,%d" % (round(F.OUTLINE[2] * mil), round(F.OUTLINE[3] * mil))
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: ["pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 " + box])
    seen, real = {}, layout.plan_placement

    def spy(*a, **kw):
        seen.update(kw)
        seen["plan"] = real(*a, **kw)
        return seen["plan"]
    monkeypatch.setattr(layout, "plan_placement", spy)
    try:
        bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, [dict(p, lib_ref=p["ref"]) for p in parts], replace=True)
    except Exception:       # noqa: BLE001  (only the plan is looked at)
        pass
    return seen


def test_replace_does_not_start_from_the_board_on_the_table(tmp_path, monkeypatch):
    """Same BOM -> same board: the plan of a replace is the plan of an empty board, whatever stands on the table now (also a board the
    student moved parts on). Run 2 on run 1's result must be run 1."""
    from w20_helpers import previous_of
    parts = F.build_parts()
    fresh = layout.plan_placement(parts, F.FPS, F.OUTLINE)
    board1 = dict(doc_of_plan(parts, F.FPS, fresh), texts=[])
    prev, poses = previous_of(board1, parts)
    drifted = layout.plan_placement(parts, F.FPS, F.OUTLINE, previous=prev, poses=poses)      # what the old place_on made of run 2
    board2 = dict(doc_of_plan(parts, F.FPS, drifted), texts=[])
    key = lambda plan: sorted((p["ref"], p["x"], p["y"], p["rot"]) for p in plan["places"])   # noqa: E731
    assert key(drifted) != key(fresh)                      # the premise: a plan that starts from the table does drift
    run1 = _place_on_plan(tmp_path, monkeypatch, board1)
    assert not run1.get("previous") and not run1.get("poses")
    run2 = _place_on_plan(tmp_path, monkeypatch, board2)
    assert key(run1["plan"]) == key(run2["plan"])
    assert run1["plan"]["warnings"] == run2["plan"]["warnings"]


def test_cap_warning_and_was_line_name_the_target_in_one_wording():
    """W20/3: the warning of a far cap and the 'was N mm in the previous placement' line of the same cap say the same target
    (part, pin number, pin name), from the one function layout.pin_text."""
    from test_altium_layout_decap_xtal import mcu, part
    parts = [mcu("+3V3", ("OSC_IN", "OSC_OUT")), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    pads = [{"ref": "U1", "name": "6", "x_mm": 20.0, "y_mm": 10.0}, {"ref": "C1", "name": "1", "x_mm": 30.0, "y_mm": 10.0},
            {"ref": "C1", "name": "2", "x_mm": 31.0, "y_mm": 10.0}]
    now = layout.constraint_records({"pads": pads}, parts)
    was = layout.regression_warnings({"C1": dict(now["C1"], mm=1.5)}, now)
    told = [str(w) for w in layout.decap_distance_warnings({"pads": pads}, parts) if str(w).startswith("C1 ")]
    assert was and told
    target = layout.pin_text(now["C1"]["ic"], now["C1"]["pin"], now["C1"].get("name", ""))
    assert "VDD" in target and target in str(was[0]) and target in told[0], (target, was, told)


def _place_with_table(tmp_path, monkeypatch, parts, table):
    """place_on(replace=True) of the small decap fixture with `table` on the table; after the writer ran, read-back = the plan's board."""
    from test_altium_layout_decap_xtal import FPS, OUT
    from test_p30_decap_rerun import _saved
    lib, pcb = tmp_path / "L.PcbLib", tmp_path / "B.PcbDoc"
    lib.write_bytes(b"x")
    pcb.write_bytes(b"pcb")
    state, kw = {"plan": None, "wrote": False}, {}
    real = layout.plan_placement
    box = "box_mil=0,0,%d,%d" % (OUT[2] / 0.0254, OUT[3] / 0.0254)

    def spy(*a, **k):
        kw.update(k)
        state["plan"] = real(*a, **k)
        return state["plan"]

    def runner(cmds, **k):
        state["wrote"] = state["wrote"] or len(cmds) > 2
        return ["pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 " + box]

    def reader(p, geometry=False):
        return dict(_saved(state["plan"], parts) if state["wrote"] else table, texts=[], tracks=[])
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": list(FPS.values())})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: None)
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", reader)
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    monkeypatch.setattr(bridge, "run_commands", runner)
    monkeypatch.setattr(layout, "plan_placement", spy)
    res = bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, [dict(p, lib_ref=p["ref"]) for p in parts], replace=True)
    return res, kw


def test_place_on_never_passes_previous_or_poses_to_the_planner(tmp_path, monkeypatch):
    from test_altium_layout_decap_xtal import FPS, OUT
    from test_p30_decap_rerun import _parts, _saved
    parts = _parts(2)
    table = _saved(layout.plan_placement(parts, FPS, OUT), parts)
    _, kw = _place_with_table(tmp_path, monkeypatch, parts, table)
    assert "previous" not in kw and "poses" not in kw


def test_a_cap_worse_than_the_board_on_the_table_is_named_through_place_on(tmp_path, monkeypatch):
    """The board on the table has C1 right at its supply pin; the new plan puts it elsewhere (changed inputs): the line 'was N mm in the
    previous placement' fires through place_on, the target named by layout.pin_text."""
    from test_altium_layout_decap_xtal import FPS, OUT
    from test_p30_decap_rerun import _parts, _saved
    parts = _parts(2)
    table = _saved(layout.plan_placement(parts, FPS, OUT), parts)
    pin = layout.constraint_records(table, parts)["C1"]["pin"]        # the pin the new plan measures C1 to: the same target is compared
    pad = next(p for p in table["pads"] if p["ref"] == "U1" and p["name"] == pin)
    for p in table["pads"]:
        if p["ref"] == "C1":
            p["x_mm"], p["y_mm"] = pad["x_mm"] + (0.4 if p["name"] == "1" else 1.2), pad["y_mm"]
    res, _ = _place_with_table(tmp_path, monkeypatch, parts, table)
    was = [str(w) for w in res["warnings"] if "in the previous placement" in str(w) and str(w).startswith("C1 ")]
    assert was, res["warnings"]
    rec = layout.constraint_records(table, parts)["C1"]
    assert layout.pin_text(rec["ic"], rec["pin"], rec.get("name", ""), rec.get("label", "")) in was[0]
