"""F5: Place after a hand move. The parts the student moved stay, every other part stays too, and only a part that must move
(not on the board yet, now in a moved part's way, a cap or crystal of a moved part beyond its limit) moves, as little as possible.
Nothing to move: no Altium write, the routing stays. The same Place pressed again gives the same board. A changed outline or a
part that cannot stay is said plainly, with the full placement offered. Altium is faked: nothing here starts it."""
import copy
import json
import pathlib

import pytest

import serve
from altium import bridge, layout
import test_s4b1_bom_page as _h
from test_hand_edits import _comp, _outline

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = json.loads((ROOT / "tests" / "fixtures" / "placer" / "sensor_board_4l.json").read_text(encoding="utf-8"))
PARTS, FPS = FIX["parts"], FIX["footprints"]
OUT = [0.0, 0.0, 60.0, 60.0]


def _rules():
    return {"fixed": {}, "keepouts": [], "edge": {}, "apart": [], "antenna": {}}


def _dirs():
    d = {p["ref"]: layout.opening_dir(FPS[p["footprint"]]) for p in PARTS if layout.is_connector(p["ref"])}
    return {r: v for r, v in d.items() if v is not None}


@pytest.fixture(scope="module")
def base():
    plan = layout.plan_placement(copy.deepcopy(PARTS), FPS, OUT, clearance_mm=FIX["clearance_mm"], connector_dirs=_dirs(),
                                 edge_copper_mm=FIX["edge_copper_mm"], rules=_rules())
    return {p["ref"]: (p["x"], p["y"], p["rot"]) for p in plan["places"]}


def _keep(board, hand, moved_now, was):
    return layout.keep_placement(copy.deepcopy(PARTS), FPS, OUT, board, hand, moved_now, clearance_mm=FIX["clearance_mm"],
                                 connector_dirs=_dirs(), edge_copper_mm=FIX["edge_copper_mm"], rules=_rules(), was=was)


def _moved(base, ref, dx=3.0):
    x, y, r = base[ref]
    board = dict(base)
    board[ref] = (round(x + dx, 4), y, r)
    return board


def _poses(res):
    return {p["ref"]: (p["x"], p["y"], p["rot"]) for p in res["places"]}


def _findings(poses):
    return sorted(str(w) for w in layout.decap_distance_warnings(layout.pose_doc(PARTS, FPS, poses), PARTS))


# the six single hand moves of the measurements (3 mm to the right): which other parts Keep moves
SIX = {"U1": None, "Y1": {"C9", "C10"}, "U2": {"C7"}, "R1": set(), "D1": {"C3"}}


@pytest.mark.parametrize("ref", sorted(SIX))
def test_keep_moves_only_what_must_move(base, ref):
    board = _moved(base, ref)
    res = _keep(board, {ref}, {ref}, {ref: base[ref]})
    assert not res["refusal"] and not res["errors"] and res["new"] == []
    got = _poses(res)
    assert got[ref] == board[ref]                                            # the hand move is never undone
    moved = {r for r in got if r != ref and got[r] != board[r]}
    assert moved == set(res["move"])                                         # every part that moved is named, with its reason
    assert all(got[r] == board[r] for r in board if r not in res["move"])    # every other part is exactly where it was
    if SIX[ref] is None:          # the MCU: its own caps and crystal follow it; never more than its group
        assert moved and moved <= {"C3", "C4", "C8", "C9", "C10", "C11", "C12", "Y1", "Y2"}
    else:
        assert moved == SIX[ref]
    assert res["unchanged"] == (not moved)
    assert all(res["move"][r] for r in res["move"])


def test_a_cap_dragged_onto_its_chip_is_refused_with_the_full_placement_offered(base):
    res = _keep(_moved(base, "C3"), {"C3"}, {"C3"}, {"C3": base["C3"]})
    assert res["refusal"] and "C3" in res["refusal"] and "U1" in res["refusal"] and "place everything again" in res["refusal"]


def test_nothing_to_move_says_so_and_keeps_the_routing(base):
    res = _keep(_moved(base, "R1"), {"R1"}, {"R1"}, {"R1": base["R1"]})
    assert res["unchanged"] and res["move"] == {}
    said = layout.keep_words(res, ["R1"])
    assert said == ["Kept R1 where you placed it by hand.",
                    "Nothing else had to move, so the board was not changed: the other parts and the routing are as they were."]


def test_a_part_not_on_the_board_yet_is_placed_and_the_rest_stays(base):
    board = _moved(base, "R1")
    gone = board.pop("C5")
    res = _keep(board, {"R1"}, {"R1"}, {"R1": base["R1"]})
    got = _poses(res)
    assert res["new"] == ["C5"] and not res["unchanged"] and "C5" in got and gone
    assert all(got[r] == board[r] for r in board)
    assert any(s.startswith("Placed C5: not on the board yet") for s in layout.keep_words(res, ["R1"]))


@pytest.mark.parametrize("ref", ["Y1", "U2", "D1"])
def test_place_again_with_nothing_changed_gives_the_same_board_three_rounds(base, ref):
    board, hand, moved, was = _moved(base, ref), {ref}, {ref}, {ref: base[ref]}
    rounds = []
    for _ in range(4):
        res = _keep(board, hand, moved, was)
        got = _poses(res)
        rounds.append((res["unchanged"], got, _findings(got)))
        board, moved, was = got, set(), {}          # Altium saves what was written; the next round sees no new hand move
    assert not rounds[0][0]
    assert all(r[0] for r in rounds[1:])            # rounds 2, 3 and 4: nothing to move, no write
    assert rounds[1][1] == rounds[2][1] == rounds[3][1] == rounds[0][1]
    assert rounds[1][2] == rounds[2][2] == rounds[3][2] == rounds[0][2]


def test_a_fresh_placement_is_the_same_as_before(base):
    again = layout.plan_placement(copy.deepcopy(PARTS), FPS, OUT, clearance_mm=FIX["clearance_mm"], connector_dirs=_dirs(),
                                  edge_copper_mm=FIX["edge_copper_mm"], rules=_rules())
    assert {p["ref"]: (p["x"], p["y"], p["rot"]) for p in again["places"]} == base


def test_a_part_outside_the_outline_is_refused(base):
    board = _moved(base, "R1")
    x, y, r = board["R1"]
    board["R1"] = (70.0, y, r)
    res = _keep(board, {"R1"}, {"R1"}, {"R1": base["R1"]})
    assert res["refusal"] and "does not fit inside the board outline" in res["refusal"]


# ---------------------------------------------------------------- the bridge: Keep mode in place_on, with Altium faked

PARTS3 = [{"ref": r, "footprint": "FP", "lib_ref": "R", "pins": []} for r in ("R1", "R2", "R3")]


def _place(monkeypatch, tmp_path, held, parts, keep_hand=True, box_mil="0,0,1181,984"):
    import altium.pcbdoc as pcbdoc
    lib = tmp_path / "L.PcbLib"
    lib.write_bytes(b"x")
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"pcb")
    fp = {"name": "FP", "pads": [{"x": 0, "y": 0, "xsize": 40, "ysize": 40, "rotation": 0, "name": "1"}], "extent": {}}
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": [fp]})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: "bk")
    monkeypatch.setattr(bridge, "_routing_lost", lambda p: {})
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {"pads": [], "tracks": _outline(), "components": held["board"], "texts": []})
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [0.0, 0.0, 30.0, 25.0])
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    held.setdefault("writes", [])

    def altium(cmds, **kw):
        if cmds[-1][0] == "PCBCHECK":
            return [f"pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 box_mil={box_mil}"]
        if any(c[0] == "PLACEFP" for c in cmds):
            held["writes"].append([c for c in cmds if c[0] == "PLACEFP"])
            held["board"] = [_comp(c[2], float(c[5]), float(c[6]), int(float(c[7]))) for c in cmds if c[0] == "PLACEFP"]
        return []
    monkeypatch.setattr(bridge, "run_commands", altium)
    return bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, [dict(p) for p in parts], size=(30, 25), replace=True, keep_hand=keep_hand)


def _first(monkeypatch, tmp_path):
    held = {"board": []}
    res = _place(monkeypatch, tmp_path, held, PARTS3)
    assert not res["problems"] and len(held["writes"]) == 1
    return held


def test_placefp_layout_is_what_the_fake_reads(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    assert sorted(c["ref"] for c in held["board"]) == ["R1", "R2", "R3"]


def test_a_hand_move_with_nothing_in_its_way_writes_nothing_three_rounds(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    before = {c["ref"]: (c["x_mm"], c["y_mm"]) for c in held["board"]}
    held["board"] = [c if c["ref"] != "R2" else _comp("R2", 26.0, 20.0, 90) for c in held["board"]]
    for _ in range(3):
        res = _place(monkeypatch, tmp_path, held, PARTS3)
        assert res["unchanged"] and res["placed"] == [] and len(held["writes"]) == 1 and res["backup"] == ""
        assert res["keep_said"][0] == "Kept R2 where you placed it by hand."
        assert {c["ref"]: (c["x_mm"], c["y_mm"]) for c in held["board"]} == {**before, "R2": (26.0, 20.0)}
    assert "Nothing else had to move" in serve.place_summary(res)


def test_a_new_part_is_placed_and_the_others_stay(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    held["board"] = [c if c["ref"] != "R2" else _comp("R2", 26.0, 20.0, 90) for c in held["board"] if c["ref"] != "R3"]
    before = {c["ref"]: (c["x_mm"], c["y_mm"], c["rotation"]) for c in held["board"]}
    res = _place(monkeypatch, tmp_path, held, PARTS3)
    assert not res["unchanged"] and res["new"] == ["R3"] and len(held["writes"]) == 2
    after = {c["ref"]: (c["x_mm"], c["y_mm"], c["rotation"]) for c in held["board"]}
    assert {r: after[r] for r in before} == before and "R3" in after
    assert any(s.startswith("Placed R3") for s in res["keep_said"])
    assert "Every other part stayed where it was" in serve.place_summary(res)


def test_a_changed_outline_is_refused_with_the_full_placement_offered(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    held["board"] = [c if c["ref"] != "R2" else _comp("R2", 20.0, 15.0, 90) for c in held["board"]]
    with pytest.raises(bridge.BridgeError) as e:
        _place(monkeypatch, tmp_path, held, PARTS3, box_mil="0,0,1575,984")
    assert "The board outline changed since the last placement (29.997 x 24.994 mm then, 40.005 x 24.994 mm now)" in str(e.value)
    assert "Nothing was changed" in str(e.value) and e.value.full_offer and len(held["writes"]) == 1


def test_a_part_flipped_by_hand_is_refused_with_the_full_placement_offered(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    held["board"] = [c if c["ref"] != "R2" else {**c, "layer": "BOTTOM"} for c in held["board"]]
    with pytest.raises(bridge.BridgeError) as e:
        _place(monkeypatch, tmp_path, held, PARTS3)
    assert "R2 was moved to the bottom side by hand" in str(e.value) and e.value.full_offer and len(held["writes"]) == 1


def test_place_everything_again_moves_the_hand_part_too(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    held["board"] = [c if c["ref"] != "R2" else _comp("R2", 26.0, 20.0, 90) for c in held["board"]]
    res = _place(monkeypatch, tmp_path, held, PARTS3, keep_hand=False)
    assert not res.get("unchanged") and res["kept_by_hand"] == [] and len(held["writes"]) == 2
    assert next(c for c in held["board"] if c["ref"] == "R2")["x_mm"] != 26.0


def test_place_check_names_the_hand_moves_and_the_missing_parts(monkeypatch, tmp_path):
    held = _first(monkeypatch, tmp_path)
    held["board"] = [c if c["ref"] != "R2" else _comp("R2", 26.0, 20.0, 90) for c in held["board"] if c["ref"] != "R3"]
    pcb = tmp_path / "B.PcbDoc"
    st = bridge.hand_state(pcb, {"R1", "R2", "R3"})
    assert st["moved_now"] == ["R2"] and st["hand"] == ["R2"] and st["flipped"] == [] and st["outline"] == [0.0, 0.0, 29.997, 24.994]
    monkeypatch.setattr(bridge, "_linked", lambda p: tmp_path / "P.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: pcb)
    monkeypatch.setattr(bridge, "_netlist_parts", lambda p: [dict(x) for x in PARTS3])
    monkeypatch.setattr(bridge, "_place_file_refusals", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "_place_inputs", lambda *a, **k: None)
    import constraints
    monkeypatch.setattr(constraints, "blocking", lambda p: "")
    monkeypatch.setattr(bridge, "run_commands", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Altium was asked")))
    assert bridge.place_check("p") == {"hand": ["R2"], "moved_now": ["R2"], "missing": ["R3"], "flipped": []}


def test_the_refusal_offers_place_everything_again(monkeypatch):
    err = bridge.BridgeError("The board outline changed. Nothing was changed.")
    err.full_offer = True
    monkeypatch.setattr(serve, "_run_mark", lambda *a, **k: None)
    monkeypatch.setattr(serve, "_step_note", lambda *a, **k: None)
    code, body = serve._step_failed("p", None, "place", [], serve._CONSENT_ACTION["place"], err, False)
    assert code == 400 and body["full_offer"] is True


# ---------------------------------------------------------------- the page: the one question

PAGE = """
  const asked = [], sent = [];
  askConfirm = async o => { asked.push(o); return %s; };
  api = async (url, body) => {
    sent.push([url, body || null]);
    if (url === '/api/altium/place-check') return %s;
    return {summary: 'done'};
  };
  refresh = async () => {}; loadAltium = () => {}; renderCenter = () => {}; pvPollStart = () => {}; pvPollStop = () => {};
  pvAltiumLinked = () => true;
  (async () => {
    pcbOutline = {parts: 5};
    %s
    console.log(JSON.stringify({asked, sent, note: pvNote.pcb || null, acts: pvNote.pcb ? pvNoteActs(pvNote.pcb, 'pcb') : ''})); process.exit(0);
  })();
"""
HAND = "{can_place: true, refusal: null, hand: ['U1'], moved_now: ['U1'], missing: ['C5'], flipped: []}"


def _page(answer, check, run="await pvRunStep('place', false);"):
    keep = _h.FILES
    _h.FILES = keep + tuple(f for f in ("js/views/pins.js", "js/views/previews.js") if f not in keep)
    try:
        return json.loads(_h.node(PAGE % (answer, check, run)))
    finally:
        _h.FILES = keep


def test_a_hand_move_asks_one_question_with_two_ways():
    out = _page("true", HAND)
    assert len(out["asked"]) == 1
    q = out["asked"][0]
    assert q["title"] == "Place the parts again?" and q["confirm"] == "Keep the other parts where they are" and q["alt"] == "Place everything again"
    assert q["text"].startswith("You moved U1 by hand. Keep the other parts where they are:") and "C5 is placed" in q["text"]
    assert "the routing is removed only if something moves" in q["text"] and "Place everything again: every part is placed anew, U1 too, and the routing is removed." in q["text"]
    assert out["sent"][-1] == ["/api/altium/place", {"replace": True}]


def test_place_everything_again_sends_ignore_hand():
    out = _page("'alt'", HAND)
    assert out["sent"][-1] == ["/api/altium/place", {"replace": True, "ignore_hand": True}]


def test_cancel_changes_nothing():
    out = _page("false", HAND)
    assert [s[0] for s in out["sent"]] == ["/api/altium/place-check"]


def test_no_hand_move_keeps_todays_question():
    out = _page("true", "{can_place: true, refusal: null, hand: [], moved_now: [], missing: [], flipped: []}")
    assert [q["title"] for q in out["asked"]] == ["Place the parts again?"] and "alt" not in out["asked"][0]
    assert out["asked"][0]["confirm"] == "Replace the placement, keep my hand moves"


def test_the_place_result_has_no_separate_ignore_hand_button():
    out = _page("true", HAND, "await pvFinish('place', {summary: 'Kept U1 where you placed it by hand.', kept_by_hand: ['U1'], warnings: []}, false, {replace: true});")
    assert "ignoring my hand moves" not in out["acts"]


def test_a_refused_keep_offers_place_everything_again():
    out = _page("true", HAND, "await pvFinish('place', {error: 'The board outline changed. Nothing was changed.', full_offer: true}, false, {replace: true});")
    assert 'data-act="altium-step"' in out["acts"] and "Place everything again" in out["acts"] and 'data-ignorehand="1"' in out["acts"]
