"""Route the rest is offered and run from the board's own state: a non-stale check with open connections and copper, no route-plan.pkl needed."""
import pathlib

import pytest

import board_results
import readiness
import stages
from altium import bridge, route_cache

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
UNROUTED = "Un-Routed Net Constraint: Net BOOT0 Between Pad SW2-1(1,1)(Top Layer) And Pad U1-44(2,2)(Top Layer)"


def _model(monkeypatch, tmp_path, unrouted=1, stale=False, violations=(UNROUTED,), copper=True):
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"board")
    chk = {"stale": stale, "drc": {"unrouted": unrouted, "violations": list(violations)}, "summary": {}}
    monkeypatch.setattr(board_results.store, "pdir", lambda p: tmp_path)          # no route-plan.pkl in it
    monkeypatch.setattr(stages, "_linked_pcb", lambda p: pcb)
    monkeypatch.setattr(stages, "copper_nets", lambda p: 32)
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: copper)
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": chk})
    monkeypatch.setattr(bridge, "_size_offer", lambda p, r: [70, 70])
    assert not (tmp_path / route_cache.NAME).exists()
    return board_results._route_rest("p", {})


def test_a_fresh_check_with_one_open_connection_gets_the_offer_without_a_plan_file(monkeypatch, tmp_path):
    assert _model(monkeypatch, tmp_path) == {"route_rest": {"open": ["BOOT0"], "routed": 31, "size": [70, 70], "situs": "Try Altium's autorouter on the 1 open net"}}


def test_a_stale_check_a_clean_check_or_no_copper_get_no_offer(monkeypatch, tmp_path):
    assert _model(monkeypatch, tmp_path, stale=True) == {}
    assert _model(monkeypatch, tmp_path, unrouted=0) == {}
    assert _model(monkeypatch, tmp_path, copper=False) == {}


def test_the_rest_run_is_built_from_the_board_and_adds_to_its_copper(monkeypatch, tmp_path):
    seen = {}

    def fake_route_on(prj, pcb, **kw):
        seen.update(kw)
        raise bridge.BridgeError("stop here")
    _model(monkeypatch, tmp_path)
    for name, val in (("_linked", tmp_path), ("_project_pcb", tmp_path / "b.PcbDoc"), ("off_board_line", lambda x: ""), ("parts_off_board", lambda p: []),
                      ("rules_missing", lambda p: []), ("capabilities_cached", lambda: None), ("net_current_inputs", lambda p: {}),
                      ("python_keepouts", lambda *a: []), ("route_on", fake_route_on)):
        monkeypatch.setattr(bridge, name, val if callable(val) else (lambda *a, _v=val, **k: _v))
    with pytest.raises(bridge.BridgeError):
        bridge.route_pcb("p", keep_partial=True)
    assert seen["rest_nets"] == ["BOOT0"]
    seen.clear()
    with pytest.raises(bridge.BridgeError):
        bridge.route_pcb("p", keep_partial=False)
    assert seen["rest_nets"] is None


def test_route_on_lets_a_board_with_copper_through_the_check_when_it_is_a_rest_run(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmds, **kw):
        calls.append(cmds)
        raise bridge.BridgeError("stop here")
    monkeypatch.setattr(bridge, "run_commands", fake_run)
    with pytest.raises(bridge.BridgeError):
        bridge.route_on(tmp_path, tmp_path / "b.PcbDoc", keep_partial=True, rest_nets=["BOOT0"])
    assert calls[0][1][2] == "1"        # PCBCHECK: copper is already there and is kept


def test_route_board_asks_once_before_any_run_and_the_header_shows_the_open_nets_and_the_size_button():
    assert "const rest = d.step === 'route' && d.partial !== '1' && d.replace !== '1' && d.situs !== '1' ? pvRestOk() : null;" in PREV
    assert "againLabel: 'Route all again'" in PREV
    seed = PREV[PREV.index("function pvSeedNote"):PREV.index("function drcChip")]
    assert "pvRest()" in seed and "rest.no_rest ? undefined : rest.open" in seed and "sizeOffer: rest.size" in seed and "rest.open.join(', ')" in seed
