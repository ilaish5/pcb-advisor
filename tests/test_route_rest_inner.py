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
    assert route.inner_copper(doc, 4) == [3] and route.inner_copper(doc, 2) == [2, 3]
    assert any("inner layers" in t for t in route.capability_check(doc, layers=4))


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
    made = []
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": True})
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: made.append(p) or {})
    monkeypatch.setattr(bridge.store, "manufacturing_block", lambda p: "")
    assert bridge._zip_again("p") == "" and made == ["p"]
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": False})
    assert bridge._zip_again("p") == "" and made == ["p"]          # no zip before: none is made
    monkeypatch.setattr(jlc_upload, "zip_info", lambda p: {"exists": True})
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: (_ for _ in ()).throw(OSError("disk")))
    assert "Make again" in bridge._zip_again("p")
