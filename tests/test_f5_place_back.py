"""F5 B: "Back to the previous placement". Every Place backs up the board WITH the side files that describe it (placed poses, placement
records, routed copper, the route plan); the button brings that board back, after backing up the board as it is now, so the same button
leads forward again. Offered only when the earlier board held parts. A board changed after that Place needs the one confirm. Unsaved
changes in Altium: the usual refusal, nothing changed. Altium is faked: nothing here starts it."""
import json
import pathlib

import pytest

import store
from altium import bridge, layout, route_cache
from test_hand_edits import _comp, _outline
import test_s4b1_bom_page as _h

PARTS3 = [{"ref": r, "footprint": "FP", "lib_ref": "R", "pins": []} for r in ("R1", "R2", "R3")]


class Rig:
    """A linked board whose Altium is faked: a Place writes the board file (its bytes are the placed poses), PCBCHECK reports
    `parts` on the board, REVERT is recorded, and an unsaved board refuses as the script does."""

    def __init__(self, tmp_path, monkeypatch):
        import altium.pcbdoc as pcbdoc
        self.tmp, self.mp = tmp_path, monkeypatch
        self.prj, self.pcb, self.lib = tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", tmp_path / "L.PcbLib"
        self.lib.write_bytes(b"x")
        self.pcb.write_bytes(b"[]")
        self.pdir = tmp_path / "work"
        self.pdir.mkdir()
        self.board, self.sent, self.unsaved = [], [], False
        fp = {"name": "FP", "pads": [{"x": 0, "y": 0, "xsize": 40, "ysize": 40, "rotation": 0, "name": "1"}], "extent": {}}
        monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": [fp]})
        monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
        monkeypatch.setattr(bridge, "_routing_lost", lambda p: {})
        monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {"pads": [], "tracks": _outline(), "components": self.read(), "texts": []})
        monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [0.0, 0.0, 30.0, 25.0])
        monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
        monkeypatch.setattr(bridge, "run_commands", self.altium)
        monkeypatch.setattr(bridge, "_linked", lambda p: self.prj)
        monkeypatch.setattr(bridge, "_project_pcb", lambda p: self.pcb)
        monkeypatch.setattr(store, "pdir", lambda p: self.pdir)
        monkeypatch.setattr(bridge, "_record_board_facts", lambda *a, **k: None)
        monkeypatch.setattr(bridge, "_log", lambda *a, **k: None)

    def read(self):
        return [_comp(*c) for c in json.loads(self.pcb.read_text())]

    def altium(self, cmds, **kw):
        self.sent.append([c[0] for c in cmds])
        if cmds[-1][0] == "PCBCHECK":
            if self.unsaved:
                raise bridge.unsaved_error("The board B.PcbDoc has unsaved changes in Altium; save or close it first.")
            return [f"pcbcheck rect=1 objects=2 parts={len(self.read())} tracks=0 outline_pts=4 box_mil=0,0,1181,984"]
        places = [c for c in cmds if c[0] == "PLACEFP"]
        if places:
            self.pcb.write_text(json.dumps([[c[2], float(c[5]), float(c[6]), int(float(c[7]))] for c in places]))
        return []

    def place(self, keep_hand=False):
        res = bridge.place_on(self.prj, self.pcb, self.lib, [dict(p) for p in PARTS3], size=(30, 25), replace=True, keep_hand=keep_hand)
        assert not res["problems"]
        return res

    def side(self):
        return {n: (self.tmp / n).read_text() if (self.tmp / n).is_file() else None for n in bridge.BOARD_SIDE}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    return Rig(tmp_path, monkeypatch)


def test_a_first_placement_on_an_empty_board_offers_nothing(rig):
    rig.place()
    assert bridge.previous_placement("p") is None
    with pytest.raises(bridge.BridgeError, match="no earlier placement"):
        bridge.place_back("p")


def test_back_brings_the_earlier_board_and_its_side_files_and_forward_again(rig):
    rig.place()
    (rig.tmp / bridge.ROUTED_COPPER).write_text('{"nets": {"A": []}}')        # the first board was routed ...
    rig.pcb.write_text(json.dumps([[c["ref"], c["x_mm"] + (5 if c["ref"] == "R2" else 0), c["y_mm"], c["rotation"]] for c in rig.read()]))   # ... and R2 moved by hand
    first, first_side = rig.pcb.read_bytes(), rig.side()
    assert all(first_side.values())
    rig.place()          # Place everything again: its backup holds the first board with its side files
    second, second_side = rig.pcb.read_bytes(), rig.side()
    assert second != first and second_side[bridge.ROUTED_COPPER] is None
    prev = bridge.previous_placement("p", detail=True)
    assert prev and prev["changed"] is False and prev["kind"] == "place"
    res = bridge.place_back("p")
    assert rig.pcb.read_bytes() == first and rig.side() == first_side          # the board, its routing record and its poses
    assert ["PROJECT", "REVERT"] in rig.sent and "board as it was" in res["message"]
    # forward again: the same button
    assert bridge.previous_placement("p")["kind"] == "back"
    bridge.place_back("p")
    assert rig.pcb.read_bytes() == second and rig.side() == second_side


def _place_pcb_fakes(rig, monkeypatch):
    monkeypatch.setattr(bridge, "_place_file_refusals", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "_netlist_parts", lambda p: [dict(x) for x in PARTS3])
    monkeypatch.setattr(bridge, "library_paths", lambda p: {"pcblib": rig.lib})
    import constraints
    import project as projects_mod
    monkeypatch.setattr(constraints, "bind_when_bom_settled", lambda p: [])
    monkeypatch.setattr(constraints, "blocking", lambda p: "")
    monkeypatch.setattr(constraints, "confirmed", lambda idea: [])
    monkeypatch.setattr(store, "load_idea", lambda p: {})
    monkeypatch.setattr(store, "library_manifest", lambda p: {})
    monkeypatch.setattr(bridge, "board_fit_check", lambda p: None)
    monkeypatch.setattr(bridge, "_board_size", lambda p: (30, 25))
    monkeypatch.setattr(bridge, "_clearance_mm", lambda p: 0.0)
    monkeypatch.setattr(bridge, "_unmet_requirements", lambda p, f: [])
    monkeypatch.setattr(bridge, "design_problems", lambda p: [])
    monkeypatch.setattr(projects_mod, "layers", lambda p: 2)
    monkeypatch.setattr(projects_mod, "board", lambda p: {})
    import ledger
    monkeypatch.setattr(ledger, "sync_placement", lambda p, w: None)


def test_the_route_plan_comes_back_with_its_board(rig, monkeypatch):
    rig.place()
    rig.pcb.write_text(json.dumps([[c["ref"], c["x_mm"] + 1, c["y_mm"], c["rotation"]] for c in rig.read()]))
    (rig.pdir / route_cache.NAME).write_bytes(b"plan of the first board")
    _place_pcb_fakes(rig, monkeypatch)
    bridge.place_pcb("p", replace=True, keep_hand=False)
    assert not (rig.pdir / route_cache.NAME).exists()            # a placed board never keeps the old plan ...
    bridge.place_back("p")
    assert (rig.pdir / route_cache.NAME).read_bytes() == b"plan of the first board"      # ... and gets it back with the old board


def test_a_keep_with_nothing_to_move_keeps_the_route_plan(rig, monkeypatch):
    rig.place()
    rig.pcb.write_text(json.dumps([[c["ref"], c["x_mm"] + (1 if c["ref"] == "R2" else 0), c["y_mm"], c["rotation"]] for c in rig.read()]))
    (rig.pdir / route_cache.NAME).write_bytes(b"plan of this board")
    _place_pcb_fakes(rig, monkeypatch)
    res = bridge.place_pcb("p", replace=True)
    assert res["unchanged"] and (rig.pdir / route_cache.NAME).read_bytes() == b"plan of this board"


def test_a_board_changed_after_the_placement_needs_the_one_confirm(rig):
    rig.place()
    rig.place()
    after = rig.pcb.read_bytes()
    rig.pcb.write_text(json.dumps([[c["ref"], c["x_mm"] + (4 if c["ref"] == "R1" else 0), c["y_mm"], c["rotation"]] for c in rig.read()]))
    prev = bridge.previous_placement("p", detail=True)
    assert prev["changed"] is True and "R1" in prev["what"] and "by hand" in prev["what"]
    with pytest.raises(bridge.BridgeError, match="changed after that placement"):
        bridge.place_back("p")
    assert rig.pcb.read_bytes() != after and "REVERT" not in sum(rig.sent, [])     # nothing was changed
    bridge.place_back("p", changed_ok=True)
    # forward again brings the hand move back
    bridge.place_back("p")
    assert any(c["ref"] == "R1" for c in rig.read())


def test_unsaved_changes_in_altium_get_the_usual_refusal_and_nothing_changes(rig):
    rig.place()
    rig.place()
    now, backups = rig.pcb.read_bytes(), sorted((rig.tmp / bridge.BACKUP_DIR).iterdir())
    rig.unsaved = True
    with pytest.raises(bridge.BoardUnsaved) as e:
        bridge.place_back("p")
    assert e.value.save_offer and "Ctrl+S" in str(e.value)
    assert rig.pcb.read_bytes() == now and sorted((rig.tmp / bridge.BACKUP_DIR).iterdir()) == backups


def test_a_failed_placement_is_never_the_board_to_go_back_to(rig, monkeypatch):
    rig.place()
    rig.place()
    good = bridge.previous_placement("p")["backup"]
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: ["R1 is not where the plan put it"])
    res = bridge.place_on(rig.prj, rig.pcb, rig.lib, [dict(p) for p in PARTS3], size=(30, 25), replace=True, keep_hand=False)
    assert res["problems"]
    assert bridge.previous_placement("p")["backup"] == good


def test_two_backups_in_one_second_never_share_a_folder(rig):
    a = bridge._backup(rig.prj, [rig.pcb])
    b = bridge._backup(rig.prj, [rig.pcb])
    assert a != b and pathlib.Path(a).is_dir() and pathlib.Path(b).is_dir()


def test_the_state_carries_the_offer_for_the_page(rig, monkeypatch):
    rig.place()
    rig.place()
    import board_results
    monkeypatch.setattr(board_results, "records", lambda p: [])
    assert board_results._model("p", {})["previous_placement"]["kind"] == "place"


# ---------------------------------------------------------------- the page: one button in the Place result

PAGE = """
  const asked = [], sent = [];
  askConfirm = async o => { asked.push(o); return %s; };
  toast = m => sent.push(['toast', m]);
  api = async (url, body) => { sent.push([url, body || null]); return %s[url] || null; };
  refresh = async () => {}; loadAltium = () => {}; renderCenter = () => {};
  S = {previous_placement: {made: '2026-12-16 10:20', kind: 'place'}};
  (async () => {
    %s
    console.log(JSON.stringify({asked, sent, note: pvNote.pcb || null, acts: pvNote.pcb ? pvNoteActs(pvNote.pcb, 'pcb') : ''})); process.exit(0);
  })();
"""


def _page(answer, replies, run):
    keep = _h.FILES
    _h.FILES = keep + tuple(f for f in ("js/views/pins.js", "js/views/previews.js") if f not in keep)
    try:
        return json.loads(_h.node(PAGE % (answer, replies, run)))
    finally:
        _h.FILES = keep


PLACED = "await pvFinish('place', {summary: '3 parts placed', warnings: []}, false, {replace: true});"
OK = "{'/api/altium/previous-placement': {offer: true, changed: false, made: '2026-12-16 10:20'}, '/api/altium/place-back': {ok: true, message: 'The board is back.'}}"
CHANGED = "{'/api/altium/previous-placement': {offer: true, changed: true, what: 'the routing of 4 nets', made: 'x'}, '/api/altium/place-back': {ok: true, message: 'The board is back.'}}"


def test_the_place_result_has_the_button():
    out = _page("true", OK, PLACED)
    assert "Back to the previous placement" in out["acts"] and 'data-act="altium-place-back"' in out["acts"]


def test_no_button_without_an_earlier_placement():
    out = _page("true", OK, "S = {};" + PLACED)
    assert "Back to the previous placement" not in out["acts"]


def test_the_button_after_a_reload():
    out = _page("true", OK, "S.last_place = {ts: '2026-12-16T10:20:00', summary: '3 parts placed', warnings: []}; pvNote.pcb = pvSeedNote('pcb');")
    assert "Back to the previous placement" in out["acts"]


def test_an_unchanged_board_goes_back_with_no_question():
    out = _page("true", OK, "await ACTIONS['altium-place-back']({}, {});")
    assert out["asked"] == [] and out["sent"][-1] == ["/api/altium/place-back", {}]
    assert out["note"]["text"] == "The board is back." and "Back to the previous placement" in out["acts"]       # forward again


def test_a_changed_board_asks_once_and_says_what_goes():
    out = _page("true", CHANGED, "await ACTIONS['altium-place-back']({}, {});")
    assert len(out["asked"]) == 1 and "removes the routing of 4 nets" in out["asked"][0]["text"] and out["asked"][0]["confirm"] == "Go back"
    assert out["sent"][-1] == ["/api/altium/place-back", {"changed_ok": True}]


def test_cancel_on_a_changed_board_changes_nothing():
    out = _page("false", CHANGED, "await ACTIONS['altium-place-back']({}, {});")
    assert [s[0] for s in out["sent"]] == ["/api/altium/previous-placement"]


def test_after_back_the_results_of_the_other_board_read_as_stale(rig, monkeypatch):
    import time

    import board_results
    import lineage
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: rig.pcb)
    tick = lambda: time.sleep(0.05)          # noqa: E731  Windows file times move in ~15 ms steps; real board writes are seconds apart
    rig.place()
    rig.pcb.write_text(json.dumps([[c["ref"], c["x_mm"] + 1, c["y_mm"], c["rotation"]] for c in rig.read()]))
    on_first = {"op": "route", "ok": True, "pcb_sha256": lineage.sha256_file(rig.pcb)}       # routed, DRC'd, exported on this board
    tick()
    rig.place()
    on_second = {"op": "place", "ok": True, "pcb_sha256": lineage.sha256_file(rig.pcb)}       # the last Place, its warnings, its DRC
    assert not board_results._stale("p", on_second) and board_results._stale("p", on_first)
    tick()
    t0 = time.time()
    bridge.place_back("p")
    assert rig.pcb.stat().st_mtime >= t0 - 2               # the restored file is a write of now, not the backup's old time
    assert board_results._stale("p", on_second)            # the other board's results never read as current
    assert not board_results._stale("p", on_first)         # those made on this very board are the right ones again
    tick()
    bridge.place_back("p")
    assert not board_results._stale("p", on_second) and board_results._stale("p", on_first)
