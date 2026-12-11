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
