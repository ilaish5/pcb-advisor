"""Width by current (scripts/altium/netcurrent.py, route.plan_routes widths, store.propose_net_current)."""
import json
import pathlib

import pytest

import store
import workspace
from test_autonomy import _agent_says
from test_server import get, post, server  # noqa: F401  (server is a fixture)
from altium import netcurrent, route
from test_altium_route import pad, rules


def _two_net_board(net):
    return {"pads": [pad("J1", "1", 4, 4, net), pad("J2", "1", 16, 4, net), pad("J1", "2", 4, 8, "SIG"), pad("J2", "2", 16, 8, "SIG")]}


def _widths(nets, currents=None, estimates=None, oz=1.0, rise=10.0, **kw):
    return netcurrent.net_widths(nets, rules(**kw), currents, estimates, oz, rise, is_rail=lambda n: n.startswith("+"))


def test_a_1a_rail_is_wider_than_a_01a_one():
    w = _widths(["+5V", "+3V3"], currents={"+5V": 1.0, "+3V3": 0.1})
    assert w["+5V"]["width_mm"] > w["+3V3"]["width_mm"] and w["+5V"]["source"] == "set"
    assert w["+3V3"]["width_mm"] == 0.3                            # never below the width a rail gets with no current set
    assert 0.25 < w["+5V"]["width_mm"] < 0.35                      # IPC-2221, 1 A, 10 C, 1 oz: about 0.3 mm


def test_unknown_current_gives_the_rail_default_and_says_so():
    w = _widths(["+5V", "SIG"])
    assert w["+5V"]["width_mm"] == 0.3 and w["+5V"]["source"] == "rail default" and w["+5V"]["current_a"] is None
    assert "current unknown" in w["+5V"]["note"]
    assert w["SIG"]["source"] == "rule" and w["SIG"]["width_mm"] == 0.127


def test_a_regulator_estimate_is_used_and_a_set_current_wins():
    w = _widths(["+5V", "+3V3"], estimates={"+5V": 2.0, "+3V3": 2.0}, currents={"+3V3": 0.1})
    assert w["+5V"]["source"] == "regulator" and w["+5V"]["width_mm"] > 0.6
    assert w["+3V3"]["source"] == "set" and w["+3V3"]["current_a"] == 0.1


def test_a_wider_pcbdoc_rule_wins_and_says_so():
    w = _widths(["+5V"], currents={"+5V": 1.0}, net_width={"+5V": 0.8})
    assert w["+5V"]["width_mm"] == 0.8 and w["+5V"]["source"] == "rule" and "wider and wins" in w["+5V"]["note"]


def test_a_narrower_pcbdoc_rule_is_kept_with_a_warning():
    w = _widths(["+5V"], currents={"+5V": 1.0}, net_width={"+5V": 0.15})
    assert w["+5V"]["width_mm"] == 0.15 and "narrower than needed" in w["+5V"]["note"]


def test_the_width_is_clamped_to_the_rule_maximum():
    w = _widths(["+5V"], currents={"+5V": 10.0}, width_max=1.0)
    assert w["+5V"]["width_mm"] == 1.0 and "allows at most 1 mm" in w["+5V"]["note"]


def test_a_current_out_of_range_gets_no_invented_width():
    for amps in (50.0, 0.0, -1.0):
        w = _widths(["+5V"], currents={"+5V": amps})
        assert w["+5V"]["width_mm"] is None and "outside IPC-2221 range" in w["+5V"]["note"]
    assert _widths(["+5V"], currents={"+5V": 1.0}, rise=5)["+5V"]["width_mm"] is None       # a rise outside 10-100 C
    # and the router does not invent one: the rail default is drawn, the note stays
    res = route.plan_routes(_two_net_board("+5V"), [0, 0, 20, 12], dict(rules(), net_current={"+5V": 50.0}), seconds=30, max_seconds=600)
    assert res["widths"]["+5V"]["width_mm"] == 0.3 and "outside IPC-2221 range" in res["widths"]["+5V"]["note"]
    assert res["widths"]["+5V"]["wanted_mm"] is None


def test_plan_routes_returns_the_widths_and_draws_them():
    res = route.plan_routes(_two_net_board("+5V"), [0, 0, 20, 12], dict(rules(), net_current={"+5V": 1.0}, copper_oz=1.0, temp_rise_c=10.0),
                            seconds=30, max_seconds=600)
    assert not res["failed"]
    w = res["widths"]
    assert w["+5V"]["source"] == "set" and w["+5V"]["current_a"] == 1.0 and w["+5V"]["width_mm"] == w["+5V"]["wanted_mm"] > 0.25
    assert w["SIG"]["width_mm"] == 0.127
    assert {i["width"] for i in res["items"] if i["kind"] == "track" and i["net"] == "+5V"} == {w["+5V"]["width_mm"]}
    line = netcurrent.width_line(w)
    assert line.startswith("track widths: +5V ") and "1 A, set" in line and "SIG" not in line


def test_thicker_copper_and_a_bigger_rise_make_the_track_narrower():
    one = _widths(["+5V"], currents={"+5V": 2.0})["+5V"]["width_mm"]
    two = _widths(["+5V"], currents={"+5V": 2.0}, oz=2.0)["+5V"]["width_mm"]
    hot = _widths(["+5V"], currents={"+5V": 2.0}, rise=30)["+5V"]["width_mm"]
    assert two < one and hot < one


def test_regulator_currents_from_the_bom_and_netlist():
    lines = [{"key": "U1", "refs": ["U1"], "role": "3.3 V LDO regulator", "iout_a": 0.8},
             {"key": "U2", "refs": ["U2"], "role": "LDO regulator"},                      # no rating written: no estimate
             {"key": "R1", "refs": ["R1"], "role": "pull-up", "iout_a": 5}]              # not a regulator
    sheets = [{"parts": [{"ref": "U1", "pins": [{"name": "VIN", "net": "+5V"}, {"name": "VOUT", "net": "+3V3"}]},
                         {"ref": "U2", "pins": [{"name": "VOUT", "net": "+1V8"}]}]}]
    assert netcurrent.regulator_currents(lines, sheets) == {"+3V3": 0.8}


def test_a_net_current_change_needs_approval_and_is_undoable(lte):
    p = store.propose_net_current(lte, "+5V", 1.5, reason="the motor draws 1.5 A")
    assert p["status"] == "pending" and store.classify_proposal(p) == "important"
    assert not store.may_auto_apply(p, "ask") and not store.may_auto_apply(p, "important")
    assert store.net_currents(lte) == {}                      # nothing changed before the click
    store.decide(lte, p["id"], "approved")
    assert store.net_currents(lte) == {"+5V": 1.5}
    store.undo_proposal(lte, p["id"])
    assert store.net_currents(lte) == {}
    with pytest.raises(ValueError):
        store.propose_net_current(lte, "+5V", -1)
    with pytest.raises(ValueError):
        store.propose_net_current(lte, "+5V", "lots")


# ---- the agent action, the student's own edit, the Rules tab, the docs

REPO = pathlib.Path(__file__).resolve().parent.parent


def test_the_agent_action_is_a_proposal_that_waits_in_ask_and_important_mode(server, lte, monkeypatch):
    for mode in ("ask", "important"):
        workspace.set_value("agent.autonomy", mode)
        _agent_says(monkeypatch, [{"type": "net.set_current", "net": "+5V", "amps": 0.5, "reason": "USB VBUS", "sources": ["usb.pdf"]}])
        _, st = post(server, "/api/chat", {"text": "go"}, lte)
        assert st["proposals"][-1]["status"] == "pending" and st["proposals"][-1]["kind"] == "net_current"
        assert store.net_currents(lte) == {}
    workspace.set_value("agent.autonomy", "ask")
    _agent_says(monkeypatch, [{"type": "net.set_current", "net": "+5V", "amps": -3}])
    post(server, "/api/chat", {"text": "go"}, lte)
    assert store.net_currents(lte) == {}                            # a bad amount is refused, not stored


def _a_net(project):
    from altium import bridge
    return bridge.net_current_rows(project)["all_nets"][0]


def test_a_student_set_applies_at_once_and_a_blank_clears(server, lte):
    net = _a_net(lte)
    code, body = post(server, "/api/net-currents", {"net": net, "amps": "1.5"}, lte)
    assert code == 200 and store.net_currents(lte) == {net: 1.5}
    assert store.read_jsonl(store.pdir(lte) / "net-currents.jsonl")[-1]["by"] == "student"
    code, body = get(server, "/api/net-currents", lte)
    assert code == 200 and isinstance(body["nets"], list) and body["temp_rise_c"] == 10.0 and net in body["all_nets"]
    assert any(r["net"] == net and r["current_a"] == 1.5 and r["source"] == "set" for r in body["nets"])
    assert post(server, "/api/net-currents", {"net": net, "amps": True}, lte)[0] == 400         # a JSON true is not an amount
    assert post(server, "/api/net-currents", {"net": net}, lte)[0] == 400                       # a missing amount is not a clear
    assert post(server, "/api/net-currents", {"net": "NOT_A_NET", "amps": "1"}, lte)[0] == 400
    code, body = post(server, "/api/net-currents", {"net": net, "amps": ""}, lte)
    assert code == 200 and store.net_currents(lte) == {}
    assert post(server, "/api/net-currents", {"net": net, "amps": "x"}, lte)[0] == 400


def test_route_board_reads_the_currents_again_each_time(lte):
    from altium import bridge
    net = _a_net(lte)
    assert bridge.net_current_inputs(lte)["currents"] == {}
    store.set_net_current(lte, net, 2.0)
    assert bridge.net_current_inputs(lte)["currents"] == {net: 2.0}       # route_pcb calls this on every run
    row = next(r for r in bridge.net_current_rows(lte)["nets"] if r["net"] == net)
    assert row["source"] == "set" and row["width_mm"] > 0.5


def test_a_missing_or_boolean_amps_from_the_agent_is_an_error_not_a_clear(server, lte, monkeypatch):
    net = _a_net(lte)
    store.set_net_current(lte, net, 1.0)
    workspace.set_value("agent.autonomy", "ask")
    for bad in ({"type": "net.set_current", "net": net}, {"type": "net.set_current", "net": net, "amps": True},
                {"type": "net.set_current", "net": net, "amps": False}):
        _agent_says(monkeypatch, [bad])
        _, st = post(server, "/api/chat", {"text": "go"}, lte)
        assert not any(p.get("kind") == "net_current" and p["status"] == "pending" for p in st["proposals"])
    _agent_says(monkeypatch, [{"type": "net.set_current", "net": net, "amps": None}])          # explicit null clears (after a click)
    _, st = post(server, "/api/chat", {"text": "go"}, lte)
    assert st["proposals"][-1]["changes"] == {"current_a": None} and store.net_currents(lte) == {net: 1.0}


def test_the_approval_takes_the_value_at_approval_time_and_the_card_shows_the_change(lte):
    p = store.propose_net_current(lte, "VMOT", 0.5)
    store.set_net_current(lte, "VMOT", 2.0)                                   # the student changes it meanwhile
    card = next(x for x in store.proposals(lte) if x["id"] == p["id"])
    assert card["before"] == {"current_a": 2.0} and card["note"] == "now 2 A; this sets 0.5 A"
    store.decide(lte, p["id"], "approved")
    assert store.net_currents(lte) == {"VMOT": 0.5}
    store.undo_proposal(lte, p["id"])
    assert store.net_currents(lte) == {"VMOT": 2.0}                           # the value at approval time, not at proposal time


def test_undo_goes_by_the_entry_not_the_value(lte):
    a = store.set_net_current(lte, "VLED", 1.0)
    store.set_net_current(lte, "VLED", 2.0)
    b = store.set_net_current(lte, "VLED", 1.0)                               # the same number as the first, set again
    with pytest.raises(store.UndoRefused):
        store.undo_proposal(lte, a["id"])                                     # by value this would have looked like the last change
    store.undo_proposal(lte, b["id"])
    assert store.net_currents(lte) == {"VLED": 2.0}


def test_a_hebrew_net_is_found_by_the_router_under_its_drawn_name(empty):
    from altium import bridge
    net = "+5V_מנוע"
    sheet = {"parts": [{"ref": "J1", "pins": [{"num": "1", "name": "P", "net": net}]}, {"ref": "J2", "pins": [{"num": "1", "name": "P", "net": net}]}]}
    store._write_text(store.netlist_dir(empty) / "01.json", json.dumps(sheet, ensure_ascii=False))
    store.set_net_current(empty, net, 2.0)
    inp = bridge.net_current_inputs(empty)
    (drawn,) = inp["currents"]
    assert drawn != net and all(ord(c) < 128 for c in drawn) and inp["names"] == {drawn: net}
    r = dict(rules(), net_current=inp["currents"], net_estimate=inp["estimates"])
    res = route.plan_routes(_two_net_board(drawn), [0, 0, 20, 12], r, seconds=30, max_seconds=600)
    assert not res["failed"] and res["widths"][drawn]["source"] == "set" and res["widths"][drawn]["width_mm"] > 0.6
    row = next(x for x in bridge.net_current_rows(empty)["nets"] if x["net"] == net)         # the table speaks the netlist's name
    assert row["current_a"] == 2.0 and row["width_mm"] > 0.6


def test_the_rows_use_the_boards_rules_and_show_the_last_drawn_width(lte, monkeypatch):
    from altium import bridge, pcbdoc
    net = _a_net(lte)
    doc = {"rules": [{"RULEKIND": "Width", "SCOPE1EXPRESSION": f"InNet('{net}')", "PREFEREDWIDTH": "0.8mm", "MINLIMIT": "0.8mm",
                      "MAXLIMIT": "0.8mm", "ENABLED": "TRUE"}]}
    monkeypatch.setattr(bridge, "_project_pcb", lambda project: pathlib.Path("x.PcbDoc"))
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, **k: doc)
    store.set_net_current(lte, net, 1.0)
    row = next(r for r in bridge.net_current_rows(lte)["nets"] if r["net"] == net)
    assert row["width_mm"] == 0.8 and row["source"] == "rule" and row["drawn_mm"] is None        # the board's InNet rule wins, as in the route
    store.append(lte, "altium-log.jsonl", {"op": "route-pcb", "problems": [], "restored": False, "failed": [], "drawn_widths": {net: 0.8}})
    row = next(r for r in bridge.net_current_rows(lte)["nets"] if r["net"] == net)
    assert row["drawn_mm"] == 0.8
    store.append(lte, "altium-log.jsonl", {"op": "route-pcb", "problems": ["x"], "restored": True, "failed": [], "drawn_widths": {net: 0.3}})
    assert next(r for r in bridge.net_current_rows(lte)["nets"] if r["net"] == net)["drawn_mm"] is None    # a failed route drew nothing


def test_widths_print_with_three_decimals():
    w = _widths(["+3V3"], currents={"+3V3": 0.1})["+3V3"]
    assert w["width_mm"] == 0.3 and "no current set (0.3 mm) kept" in w["note"]


def test_a_current_net_drawn_narrower_than_it_needs_is_a_problem_not_a_note():
    widths = {"+5V": {"width_mm": 0.127, "wanted_mm": 0.3, "current_a": 1.0, "source": "set", "note": "x"},
              "+3V3": {"width_mm": 0.127, "wanted_mm": 0.3, "current_a": None, "source": "rail default", "note": "y"},
              "SIG": {"width_mm": 0.127, "wanted_mm": 0.127, "current_a": None, "source": "rule", "note": ""}}
    probs = netcurrent.width_problems(widths, {"+5V": "+5V_מנוע"})
    assert len(probs) == 1 and "+5V_מנוע" in probs[0] and "1 A" in probs[0] and "0.3 mm" in probs[0] and "0.127 mm" in probs[0]
    res = route.plan_routes(_two_net_board("+5V"), [0, 0, 20, 12], dict(rules(), net_current={"+5V": 1.0}), seconds=30, max_seconds=600)
    assert res["width_problems"] == []                                         # room enough: nothing to report


def _lqfp_board(extra=()):
    """A 0.5 mm pitch QFP-style row (pads 0.3 x 1.4) whose pin 4 is the +3V3 rail, a decoupling cap and signal parts on the way."""
    pads = []
    for i in range(8):
        pads.append(pad("U1", str(i + 1), 14 + i * 0.5, 14, "+3V3" if i == 3 else f"S{i}", 0.3, 1.4))
    pads += [pad("C1", "1", 14.2, 6, "+3V3"), pad("C1", "2", 14.2, 8.5, "GND"), pad("U1", "9", 14, 16, "GND", 0.3, 1.4), pad("R9", "1", 30, 6, "GND")]
    pads += [pad(f"R{i}", "1", 6 + i * 3.0, 4, f"S{i}") for i in range(8) if i != 3]
    return {"pads": pads + list(extra)}


def test_a_rail_into_a_fine_pitch_pad_is_necked_down_not_refused():
    doc, box = _lqfp_board(), [0, 0, 40, 24]
    res = route.plan_routes(doc, box, dict(rules(), net_current={"+3V3": 3.0}), seconds=60, max_seconds=600, only={"+3V3"})
    w = res["widths"]["+3V3"]
    assert not res["failed"] and not res["width_problems"]
    assert w["width_mm"] == w["wanted_mm"] > 1.3                              # the rest of the net is as wide as 3 A needs
    (neck,) = w["necks"]
    assert neck["pad"] == "U1-4" and 0 < neck["len_mm"] <= route.NECK_MAX and neck["width_mm"] < 0.45
    assert f"necked to {neck['width_mm']:g} mm for {neck['len_mm']:g} mm at U1-4" in w["note"]
    widths = {i["width"] for i in res["items"] if i["kind"] == "track"}
    assert widths == {w["width_mm"], neck["width_mm"]}                         # only the stub is narrow
    assert route.violations(doc, res["items"], rules(), box) == []             # the exact check covers both widths
    assert "necked" in netcurrent.width_line(res["widths"])


def _walled_board():
    """A +3V3 rail that must cross a 1 mm gap through a 1.2 mm gap in a wall, and a signal net that does not."""
    walls = [pad("W1", "1", 9.6, 10, "WALL1", 18.8, 1, layer=74), pad("W2", "1", 30, 10, "WALL2", 19.6, 1, layer=74)]      # a 1.2 mm gap at x 19-20.2
    doc = {"pads": [pad("J1", "1", 5, 5, "+3V3"), pad("J2", "1", 5, 16, "+3V3"), pad("R1", "1", 10, 4, "SIG"), pad("R2", "1", 25, 4, "SIG")] + walls}
    return doc, [0, 0, 40, 20]


def test_no_room_for_a_current_net_leaves_it_open_routes_the_rest_and_says_how_to_go_on():
    doc, box = _walled_board()
    res = route.plan_routes(doc, box, dict(rules(), net_current={"+3V3": 3.0}), seconds=60, max_seconds=600)
    assert res["routed"] == ["SIG"] and [n for n, _ in res["failed"]] == ["+3V3"]
    why = dict(res["failed"])["+3V3"]
    assert "3 A needs" in why and "move parts" in why and "pour" in why and "lower its current" in why
    assert res["widths"]["+3V3"]["width_mm"] is None and res["width_problems"] == []
    # a partial route the student agreed to may draw it narrow, and then says so as a problem
    part = route.plan_routes(doc, box, dict(rules(), net_current={"+3V3": 3.0}, allow_narrow=True), seconds=60, max_seconds=600)
    assert not part["failed"] and part["widths"]["+3V3"]["width_mm"] < part["widths"]["+3V3"]["wanted_mm"]
    assert len(part["width_problems"]) == 1 and part["width_problems"][0].startswith("too narrow: +3V3 carries 3 A")
    from altium import bridge
    assert bridge._partial_ok(part["width_problems"][0])


def test_a_narrower_winning_rule_warns_and_names_the_rule():
    w = _widths(["+5V"], currents={"+5V": 2.0}, net_width={"+5V": 0.2})
    warn = netcurrent.width_warnings(w)
    assert len(warn) == 1 and "PcbDoc width rule on +5V (0.2 mm) is narrower than needed" in warn[0]
    assert netcurrent.width_warnings(_widths(["+5V"], currents={"+5V": 2.0}, net_width={"+5V": 0.9})) == []


def test_the_rules_tab_has_the_net_currents_table_and_the_agent_knows_the_action():
    js = (REPO / "ui" / "js" / "views" / "rules.js").read_text(encoding="utf-8")
    assert "/api/net-currents" in js and "data-net-amps" in js and "'Net currents'" in js
    assert "netsKey()" in js and "id=\"nc-net\"" in js and "all_nets" in js and "temp_rise_c" in js and "10 &deg;C" not in js
    agents = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert '"net.set_current"' in agents and len(agents.splitlines()) <= 150
    skill = (REPO / "runtime" / "skills" / "placement-and-routing-plan" / "SKILL.md").read_text(encoding="utf-8")
    assert "net.set_current" in skill
    assert all(len(l) <= 160 for l in skill.splitlines()[3:])


def test_the_rules_tab_names_the_usb_pair_before_any_routing(lte, monkeypatch):
    """A25: the rows said nothing of the pair the router couples, and the limit text denied it. The pair, its width and gap come from the netlist."""
    from altium import bridge
    import limits
    sheet = {"parts": [{"ref": "J1", "pins": [{"name": "D+", "num": "A6", "net": "USB_DP"}, {"name": "D-", "num": "A7", "net": "USB_DM"},
                                              {"name": "VBUS", "num": "A4", "net": "VBUS"}]}]}
    monkeypatch.setattr(bridge, "_sheets", lambda project: [("01", "Main", sheet)])
    rows = bridge.net_current_rows(lte)
    assert len(rows["pairs"]) == 1 and {rows["pairs"][0]["p"], rows["pairs"][0]["n"]} == {"USB_DP", "USB_DM"}
    assert rows["pairs"][0]["width_mm"] >= 0.2 and rows["pairs"][0]["gap_mm"] >= rows["pairs"][0]["width_mm"]
    assert any(r["net"] == "VBUS" and r["width_mm"] >= 0.3 for r in rows["nets"])
    assert "does not route differential pairs" not in limits.BY_ID["L09"]["says"] and "USB D+/D-" in limits.BY_ID["L09"]["says"]


def test_a_pair_known_only_by_pin_name_is_not_listed(lte, monkeypatch):
    """The router sees net names and pad numbers, never schematic pin names: the tab must not promise a coupled pair it will not draw."""
    from altium import bridge
    sheet = {"parts": [{"ref": "U1", "pins": [{"name": "USB_DP", "num": "1", "net": "N1"}, {"name": "USB_DM", "num": "2", "net": "N2"}]}]}
    monkeypatch.setattr(bridge, "_sheets", lambda project: [("01", "Main", sheet)])
    assert bridge.net_current_rows(lte)["pairs"] == []
