"""Batch B1 (13/12 live run): one-click step buttons, the stale Layout dot, route time, stalled-net words, Place chip words, parts-block hint, Update-from-Altium notice."""
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def test_c31_a_resized_board_is_amber_not_hollow(empty):
    import stages
    lt = {"place": {"ok": True, "seq": 0, "stale": True}}
    st = stages.pcb_stage(empty, {"altium_ok": {"place-pcb": True}}, lt)
    assert st["state"] == "issues" and st["severity"] == "warn" and "changed since" in st["reason"] and st["next"]["label"] == "Route the board"
    lt = {"place": {"ok": True, "seq": 0, "stale": False}}
    assert stages.pcb_stage(empty, {"altium_ok": {"place-pcb": True}}, lt)["state"] == "in_progress"       # an unchanged board is as before
    lt = {"place": {"ok": True, "seq": 0, "stale": True}, "route": {"ok": True, "seq": 1, "stale": False, "summary": {}}}
    assert stages.pcb_stage(empty, {"altium_ok": {"route-pcb": True}}, lt)["state"] == "in_progress"       # the newest step is current: the older record's staleness is the route itself


def test_c34_route_summary_says_how_long():
    import serve
    s = "27 nets routed with 409 tracks and 89 vias, saved; own check: no open nets"
    assert serve._summary_with_time(s, 340).startswith("27 nets routed with 409 tracks and 89 vias in 5 min 40 s, saved")
    assert serve._summary_with_time(s, 42).startswith("27 nets routed with 409 tracks and 89 vias in 42 s,")
    assert serve._summary_with_time("something else", 42) == "something else"
    assert serve._summary_with_time(serve._summary_with_time(s, 340), 340).count("5 min 40 s") == 1
    assert "_summary_with_time(body.get(\"summary\")" in (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")


def test_c30_block_geometry():
    import board_results as br
    out = [0, 0, 60, 60]
    centred = br.block_geometry(out, [[10, 10, 50, 50]])
    assert not centred["hint"]
    corner = br.block_geometry(out, [[0, 0, 40, 40]])       # old corner: right third and top empty
    assert corner["off_centre"] and corner["hint"]
    small = br.block_geometry(out, [[25, 25, 35, 35]])      # centred but a large empty area
    assert small["empty"] and small["hint"] and not small["off_centre"]
    assert br.block_geometry(out, []) is None


def test_ui_one_question_instead_of_two_clicks():
    run = PREV[PREV.index("async function pvRunStep"):PREV.index("function pvResultTone")]
    assert "r.needs_replace && !replace" in run and "askConfirm(" in run and "pvRunStep(step, true" in run       # C26/C35/C36
    click = PREV[PREV.index("onAct('altium-step'"):PREV.index("onAct('alt-update-now'")]
    assert "askConfirm(" in click and "alt: 'Route all again'" in click and "pvNote.pcb = " not in click.split("onAct('altium-step-stop'")[0].split("const PV_NEXT_RUNS")[0]


def test_ui_next_route_button_runs_the_step():          # C32
    i = PREV.index("const PV_NEXT_RUNS")
    seg = PREV[i:i + 900]
    assert "'Route the board': 'route'" in seg and "'Place parts': 'place'" in seg and "ACTIONS['altium-step']" in seg and "ACTIONS['stage-next']" in seg


def test_ui_stalled_nets_words_and_place_chip_and_unsynced_cause():
    assert "improving" in PREV and "p.unit !== 'nets'" in PREV                  # C33
    label = PREV[PREV.index("function pvWarnLabel"):PREV.index("function pvWarnGroupsHTML")]
    assert "for information" in label and "needs" in label                      # C24
    assert "kind: 'unsynced'" in PREV and "pvAltChanged" in PREV                # C38
    assert re.search(r"pvBlockHint\(\)", PREV) and "parts_block" in PREV       # C30
