"""Batch AA: no dead end on a board with inner copper, one routed count, a monotone "at best" count, the zip made again with the outputs."""
import pytest

import stages
from altium import bridge, route
from test_route_rest_board import PREV, _model


def test_a_board_with_inner_copper_gets_no_rest_offer_but_the_size_with_the_net_named(monkeypatch, tmp_path):
    monkeypatch.setattr(stages, "inner_copper", lambda p, layers=None: [3])
    res = _model(monkeypatch, tmp_path)["route_rest"]
    assert res["size"] == [70, 70] and res["open"] == ["BOOT0"]
    assert res["no_rest"].startswith("BOOT0 stays open: ") and "Set the board to 70 × 70 mm" in res["no_rest"]
    assert "pvRestOk" in PREV and "sizePrimary" in PREV and "rest.no_rest" in PREV


def test_the_rest_run_is_refused_at_once_with_a_whole_sentence(monkeypatch, tmp_path):
    monkeypatch.setattr(stages, "inner_copper", lambda p, layers=None: [3])
    _model(monkeypatch, tmp_path)
    for name, val in (("_linked", tmp_path), ("_project_pcb", tmp_path / "b.PcbDoc"), ("off_board_line", ""), ("parts_off_board", []),
                      ("rules_missing", []), ("capabilities_cached", None)):
        monkeypatch.setattr(bridge, name, lambda *a, _v=val, **k: _v)
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: pytest.fail("no run is started"))
    with pytest.raises(bridge.BridgeError) as e:
        bridge.route_pcb("p", keep_partial=True)
    assert str(e.value).startswith("BOOT0 stays open: ") and "Nothing was changed." in str(e.value)


def test_inner_copper_is_one_function_for_the_check_and_the_offer():
    doc = {"tracks": [{"layer": 3, "net": "A"}], "regions": [{"layer": 2, "polygon": True}]}
    assert route.inner_copper(doc, 4) == [] and route.inner_copper(doc, 2) == [2, 3]       # the router's own track on Mid-Layer 2 and the plane pour are no refusal on 4 layers
    hand = {"tracks": [{"layer": 5, "net": "A"}]}
    assert route.inner_copper(hand, 4) == [5] and any("inner layers" in t for t in route.capability_check(hand, layers=4))


def test_routed_is_all_nets_minus_open(monkeypatch, tmp_path):
    assert _model(monkeypatch, tmp_path)["route_rest"]["routed"] == 31      # 32 nets, 1 open
    import inspect
    assert "pads" in inspect.getsource(stages._pcb_read) and "tracks" not in inspect.getsource(stages.copper_nets)


def test_the_at_best_count_never_goes_down_across_attempts():
    c = route.Clock(120, 600, progress=None, total=32, t0=1.0)
    c.note(28)
    c.attempt_begin("attempt 2 of 4")
    c.note(5)
    assert c.snapshot()["done"] == 28 and c.what_now().startswith("Routed 28 of 32") and "taken up" not in c.what_now()
    c.note(25)
    c.attempt_begin("rest, retry 1")
    c.note(0)
    assert c.snapshot()["done"] == 28
    c.note(30)
    assert c.snapshot()["done"] == 30


def test_the_outputs_step_makes_an_existing_zip_again(monkeypatch):
    import jlc_upload
    from pathlib import Path
    made = []
    ok = {"ok": True, "missing": [], "empty": []}
    st = type("S", (), {"st_mtime": 100.0})()
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": True})
    monkeypatch.setattr(jlc_upload, "find_set", lambda p: {"gerbers": [(Path("a.GTL"), st)], "drills": []})
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: made.append(p) or {"warnings": ["X2 look"]})
    monkeypatch.setattr(bridge.store, "manufacturing_block", lambda p: "")
    assert bridge._zip_again("p", ok, 50.0) == ["X2 look"] and made == ["p"]          # gerber_zip's warnings are passed on
    for bad in ({"ok": False, "missing": [], "empty": []}, {"ok": True, "missing": ["GTO"], "empty": []}, {"ok": True, "missing": [], "empty": ["a"]}, None):
        assert "not made again" in bridge._zip_again("p", bad, 50.0)[0]
    assert "not from this run" in bridge._zip_again("p", ok, 200.0)[0]          # an old Gerber set is never packed as built now
    assert made == ["p"]
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": False})
    assert bridge._zip_again("p", ok, 50.0) == [] and made == ["p"]          # no zip before: none is made
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": True})
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: (_ for _ in ()).throw(OSError("disk")))
    assert "Make again" in bridge._zip_again("p", ok, 50.0)[0]


def test_a_rest_retry_counts_in_the_boards_unit_and_never_claims_all_routed_with_open_nets():
    c = route.Clock(120, 600, progress=None, total=0, t0=1.0)
    c.attempt_begin("rest, retry 1", unit=(30, 32))          # 30 routed outside the ripped set, 32 nets in all
    c.note(0, total=3)                                       # the engine's own total is the ripped set (3)
    assert c.total == 32 and c.best_done == 30
    c.note(1, total=3)
    assert c.best_done == 31 and c.total == 32 and c.snapshot()["open"] == 1
    c.attempt_begin("rest, retry 2", unit=(28, 32))
    c.note(2, total=5)
    assert c.best_done == 31 and "31 of 32" in c.what_now()
