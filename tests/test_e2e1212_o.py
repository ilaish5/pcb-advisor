"""Batch O of the 12/12 student run: a kept route plan (O1), the failure message (O2), the longest routing time (O3), one board-size rule (O4),
the fab-reject class (O5) and warnings with an action (O6). Offline; the Altium calls are faked."""
import pathlib

import pytest

import ledger
import readiness
import serve
from altium import bridge, layout, route, route_cache
from test_altium_layout_decap_xtal import FPS, OUT, _caps, _walled
from test_altium_route_bridge import _route_fakes
from test_chat_turns import call, server  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- O1: the kept plan

def _plan(failed):
    return {"items": [], "routed": ["A"], "failed": failed, "stats": {"tracks": 0, "vias": 0}, "widths": {}, "pairs": [], "pour": None}


def test_the_key_follows_the_board_the_rules_and_the_inputs_but_not_allow_narrow(tmp_path):
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"board one")
    base = route_cache.key(pcb, {"clearance": 0.2, "net_current": {"VBUS": 1.0}}, layers=2, pitch=0.1)
    assert base and base == route_cache.key(pcb, {"clearance": 0.2, "net_current": {"VBUS": 1.0}, "allow_narrow": True}, layers=2, pitch=0.1)
    assert base != route_cache.key(pcb, {"clearance": 0.25, "net_current": {"VBUS": 1.0}}, layers=2, pitch=0.1)
    assert base != route_cache.key(pcb, {"clearance": 0.2, "net_current": {"VBUS": 1.0}}, layers=4, pitch=0.1)
    assert base != route_cache.key(pcb, {"clearance": 0.2, "net_current": {"VBUS": 1.0}}, layers=2, pitch=0.05)
    pcb.write_bytes(b"board two")
    assert base != route_cache.key(pcb, {"clearance": 0.2, "net_current": {"VBUS": 1.0}}, layers=2, pitch=0.1)
    assert route_cache.key(tmp_path / "none.PcbDoc", {}) == ""


def test_a_saved_plan_comes_back_only_for_its_own_key(tmp_path):
    plan = _plan([("B", "no way")])
    assert route_cache.save(tmp_path, "k1", plan) and route_cache.load(tmp_path, "k1") == plan
    assert route_cache.load(tmp_path, "k2") is None and route_cache.load(tmp_path / "nowhere", "k1") is None
    assert not route_cache.save(None, "k1", plan) and not route_cache.save(tmp_path, "", plan)


def test_the_partial_route_takes_the_kept_plan_and_a_changed_board_plans_again(tmp_path, monkeypatch):
    _route_fakes(monkeypatch, tmp_path)
    pcb, work = tmp_path / "B.PcbDoc", tmp_path / "work"
    work.mkdir()
    pcb.write_bytes(b"board one")
    calls = []

    def fake_plan(doc, box, rules_, **kw):
        calls.append(kw)
        return _plan([("B", "no way")])
    monkeypatch.setattr(route, "plan_routes", fake_plan)
    res = bridge.route_on(tmp_path / "P.PrjPcb", pcb, plan_cache=work)
    assert len(calls) == 1 and not res["written"] and res["failed"] == [("B", "no way")]
    events = []
    with bridge.progress_to(events.append):
        try:
            bridge.route_on(tmp_path / "P.PrjPcb", pcb, keep_partial=True, plan_cache=work)       # the button: what follows the plan is not under test
        except Exception:       # noqa: BLE001
            pass
    assert len(calls) == 1, "the kept plan is used, nothing is planned again"
    assert any("nothing is planned again" in e.get("text", "") for e in events)
    pcb.write_bytes(b"board two")                       # any change of the board is another key
    try:
        bridge.route_on(tmp_path / "P.PrjPcb", pcb, keep_partial=True, plan_cache=work)
    except Exception:       # noqa: BLE001
        pass
    assert len(calls) == 2
    assert bridge.route_on(tmp_path / "P.PrjPcb", pcb, plan_cache=None) and len(calls) == 3        # no folder, no cache


# ---------------------------------------------------------------- O2: the failure message

def test_the_failure_says_how_many_which_why_and_that_nothing_was_drawn():
    said = bridge.route_failure_words(["A", "B", "C"], [("D1", "no way (pad U1-3 is boxed in)"), ("D2", "no way")], {"D1": "USB_DP"})
    assert said == "3 of 5 nets routed; USB_DP, D2 could not be routed: no way. Nothing was drawn yet."
    many = bridge.route_failure_words([], [(f"N{i}", "ran out of time") for i in range(7)])
    assert many.startswith("0 of 7 nets routed; N0, N1, N2, N3, N4 and 2 more could not be routed: ran out of time.")
    assert "DRC" not in said and bridge.route_failed_for_space([("X", "no way")]) and not bridge.route_failed_for_space([("X", "not routed (ran out of time)")])


def test_route_on_returns_the_plain_summary_and_the_board_size(tmp_path, monkeypatch):
    _route_fakes(monkeypatch, tmp_path)
    monkeypatch.setattr(route, "plan_routes", lambda *a, **k: _plan([("B", "no way")]))
    res = bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc")
    assert res["summary"] == "1 of 2 nets routed; B could not be routed: no way. Nothing was drawn yet." and [round(v) for v in res["board_mm"]] == [20, 20]


def test_a_failure_for_space_offers_the_recommended_size_and_a_time_failure_does_not(empty, monkeypatch):
    monkeypatch.setattr(bridge, "board_fit_check", lambda p: {"area": 2000.0, "size": (40, 40)})
    assert bridge._size_offer(empty, {"board_mm": [40, 40]}) == list(layout.recommend_size(2000.0, (40, 40))) == [75, 75]
    monkeypatch.setattr(bridge, "board_fit_check", lambda p: {"area": 100.0, "size": (40, 40)})
    assert bridge._size_offer(empty, {"board_mm": [40, 40]}) is None             # the board is as big as the one rule asks


def test_the_server_carries_the_size_offer_of_a_refused_step(empty):
    for step, kind in (("route", "altium.route_pcb"), ("place", "altium.place_pcb")):
        exc = bridge.BridgeError("nope")
        exc.size_offer = [60, 60]
        code, body = serve._step_failed(empty, None, step, [], kind, exc, False)
        assert code == 400 and body["size_offer"] == [60, 60]
    code, body = serve._step_failed(empty, None, "route", [], "altium.route_pcb", bridge.BridgeError("nope"), False)
    assert "size_offer" not in body


# ---------------------------------------------------------------- O3: the longest time

def test_the_running_line_says_how_long_it_can_take(tmp_path, monkeypatch):
    c = route.Clock(120, 1200, None, t0=1000.0, total=5)
    assert c.text().endswith("This can take up to about 20 min") and c.snapshot()["text"].startswith("Routing: 0 of 5")
    assert route.Clock(20, None, None, t0=1.0, total=5).text().endswith("up to about 1 min")
    assert route.Clock(20, None, None, t0=1.0).text() == "Starting"      # before the nets are counted the row says only that (W)
    _route_fakes(monkeypatch, tmp_path)
    events = []
    with bridge.progress_to(events.append):
        bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc")
    assert "Planning the routes. This can take up to about 20 min on a typical computer (it stops at 30 min at the latest)" in [e.get("text") for e in events]


# ---------------------------------------------------------------- O4: one board-size rule

@pytest.mark.parametrize("area,size", [(900, (30, 30)), (2500, (60, 40)), (1700, (45, 35)), (400, (12, 12))])
def test_a_recommended_size_is_never_called_too_small(area, size):
    rec = layout.recommend_size(area, size)
    assert rec and rec[0] * rec[1] > size[0] * size[1] and area / (rec[0] * rec[1]) <= layout.TARGET_FILL
    parts = [{"ref": "U1", "footprint": "", "package": "QFN-56"}]
    fit = layout.board_fit(parts, rec)                  # the early estimate at that size: not tight, not "may be tight"
    assert fit and not fit["tight"] and not fit["soft"] and fit["suggest"] is None
    assert layout.recommend_size(area, rec) is None and layout.recommend_size(1, size) is None


def test_the_early_estimate_and_the_refusal_recommend_the_same_size():
    parts = [{"ref": f"U{i}", "footprint": "", "package": "LQFP-48"} for i in range(8)]
    fit = layout.board_fit(parts, (40, 30))
    assert fit["suggest"] == layout.recommend_size(fit["area"], (40, 30))
    words = layout.fit_text(fit, (40, 30))
    assert layout.size_words(fit["suggest"]).split(" (")[0].replace(" mm", "") in words.replace(" mm", "") or f"{fit['suggest'][0]:g} x" in words


def test_the_placement_refusal_gives_the_outline_numbers_and_the_one_recommendation():
    from test_altium_layout import FPS as LAYOUT_FPS, PARTS
    many = [dict(p) for p in PARTS] + [{"ref": f"HX{i}", "footprint": "HDR", "pins": []} for i in range(30)]
    for side in (12, 10, 9, 8, 7, 6, 5):
        plan = layout.plan_placement(many, LAYOUT_FPS, [0, 0, side, side])
        refusal = [e for e in plan["errors"] if "no room left for tracks" in e]
        if refusal:
            break
    assert refusal and f"board outline is {side} x {side} mm ({side * side} mm2)" in refusal[0]
    w, h = plan["size_offer"]
    assert f"at least {w:g} x {h:g} mm ({w * h:.0f} mm2)" in refusal[0]
    area = float(refusal[0].split("need ")[1].split(" mm2")[0])
    assert area / (w * h) <= layout.TARGET_FILL + 0.01          # the size it asks for is not called too small by the warning


def test_a_size_warning_carries_the_size_and_the_page_has_the_button():
    w = layout.Warn("other", "too tight", size=(70, 70))
    assert layout.warning_items([w]) == [{"kind": "other", "text": "too tight", "size": [70, 70]}]
    import copy
    assert copy.deepcopy(w).size == (70, 70)
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    assert "act: 'pcb-size-set'" in js and "onAct('pcb-size-set'" in js and "set_idea: true" in js and "n.sizeOffer" in js
    assert "r.size_offer" in js


def test_the_resize_click_sets_the_idea_size_and_is_gated_like_the_resize(server, empty, monkeypatch):
    import store
    monkeypatch.setattr(bridge, "resize_outline", lambda p, w, h: {"box": [0, 0, w, h], "problems": [], "warnings": []})
    code, body = call(server, "POST", "/api/altium/outline-resize", empty, {"width": 60, "height": 60, "set_idea": True})
    assert code == 200, body
    assert store.load_idea(empty)["board"]["width_mm"] == 60
    src = (ROOT / "scripts/serve.py").read_text(encoding="utf-8")
    i = src.index("def resize_board(")
    assert "hold=False" in src[i:i + 1400] and "set_idea" in src[i:i + 1600]


# ---------------------------------------------------------------- O5: the fab-reject class

PAD_PAD = "Clearance Constraint (Gap=0.2mm) (All),(All): Clearance Constraint: (0.19mm < 0.2mm) Between Pad U1-1(1mm,2mm) on Top Layer And Pad U2-2(1.4mm,2mm) on Top Layer"
PAD_VIA = "Clearance Constraint (Gap=0.2mm) (All),(All): Clearance Constraint: (0.19mm < 0.2mm) Between Pad U1-1(1mm,2mm) on Top Layer And Via (1.1mm,2mm) from Top Layer to Bottom Layer"
UNKNOWN = "Clearance Constraint (Gap=0.2mm) (All),(All): Clearance Constraint: (0.19mm < 0.2mm) Between Region (1mm,2mm) on Top Layer And Pad U1-1(1mm,2mm) on Top Layer"
FOOT = "Clearance Constraint (Gap=0.2mm) (All),(All): Clearance Constraint: (0.12mm < 0.2mm) Between Pad Q1-1(1mm,2mm) on Top Layer And Pad Q1-2(1.3mm,2mm) on Top Layer"


def test_a_gap_above_the_fabs_minimum_is_never_a_reject_whatever_the_pair():
    for line in (PAD_PAD, PAD_VIA, UNKNOWN):
        assert readiness.line_class(line) == "JLC-accept", line
    assert readiness.line_class(FOOT) == "JLC-reject"          # 0.12 mm is below the fab's 0.15 mm
    assert readiness.line_class(PAD_VIA.replace("0.19mm <", "0.05mm <")) == "unclassified"      # the earlier decision: not guessed


def test_the_footprint_below_the_fab_minimum_is_named_for_the_agent_button():
    rows = ledger._class_rows({"drc": {"rules": {"Clearance Constraint": 2}, "violations": [PAD_PAD, FOOT], "total": 2}})
    assert rows[0]["fix_footprints"] == ["Q1"] and rows[0]["library_split"]["below"] == 1
    none = ledger._class_rows({"drc": {"rules": {"Clearance Constraint": 1}, "violations": [PAD_PAD], "total": 1}})
    assert none[0]["fix_footprints"] == []
    js = (ROOT / "ui/js/views/ledger.js").read_text(encoding="utf-8")
    assert "Ask the agent to fix this footprint" in js and "it.fix_footprints" in js and "act: 'ask-agent'" in js
    assert "fix_footprints" in ledger.public({"id": "F-1", "kind": "drc", "title": "t", "detail": "", "page": "pcb", "state": "open", "reason": "",
                                              "history": [], "fix_footprints": ["Q1"], "check": {"type": "manual"}})


# ---------------------------------------------------------------- O6: warnings with an action

def test_a_missing_part_warning_carries_the_request_and_the_page_sends_it():
    parts, keep = _walled(None)
    plan = layout.plan_placement(parts + _caps((1, 2)), FPS, OUT, keep=keep)
    short = [w for w in plan["warnings"] if w.kind == "needs_parts"]
    assert short and "add " in short[0] and short[0].ask.startswith("Propose ") and "decoupling capacitor" in short[0].ask
    assert {"kind": "needs_parts", "text": str(short[0]), "ask": short[0].ask} in layout.warning_items(plan["warnings"])
    enough = [w for w in plan["warnings"] if w.kind == "decap_distance"]
    assert all(not w.ask for w in enough)                      # a warning that only informs asks for nothing
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    assert "onAct('ask-agent'" in js and "send(d.ask, {ctx: null, generated: true})" in js and "Ask the agent to add them" in js
    assert "PV_WARN_INFORM" in js and "pvWarnNeedsYou(" in js


# ---------------------------------------------------------------- review fixes

def test_not_routed_wrapper_is_opened_and_stuck_nets_are_not_a_space_problem():
    assert bridge._short_why("not routed (ran out of time)") == "ran out of time"
    assert bridge._short_why("not routed (ran out of time: 3 s)") == "ran out of time: 3 s"
    assert bridge.route_failed_for_space([("X", "no way (pad boxed in)")]) and bridge.route_failed_for_space([("X", "not routed")])
    assert not bridge.route_failed_for_space([("X", "pad U1-1: too close to other copper for a 0.3 mm track, the minimum of its width rule")])
    assert not bridge.route_failed_for_space([("X", "not routed (ran out of search budget)")])


def test_a_new_plan_with_nothing_open_removes_the_kept_one(tmp_path):
    from altium import route_cache
    assert route_cache.save(tmp_path, "k", {"failed": ["A"]}) and route_cache.load(tmp_path, "k")
    route_cache.clear(tmp_path)
    assert route_cache.load(tmp_path, "k") is None
    assert route_cache.key(b"abc", {}, a=1) == route_cache.key(b"abc", {}, a=1) != route_cache.key(b"abd", {}, a=1)


def _pad(num, x, size, hole, rot=0):
    return f"PAD|{num}|{x}|0|{rot}|1|1|{hole}|0|0|0|{size}|{size}|1"


def test_grow_rings_aims_for_the_rule_ring_then_the_fab_minimum_and_never_toward_a_touching_pad():
    from partlib_convert import grow_rings, ring_mm, RING_RULE_MM, RING_MIN_MM
    lines, notes = grow_rings([_pad("1", 0, 50, 40), _pad("2", 1000, 50, 40)])        # room: the rule ring
    assert ring_mm(lines[0].split("|")) >= RING_RULE_MM - 1e-3 and not notes
    near = [_pad("1", 0, 50, 40), _pad("2", 60, 50, 40)]      # 10 mil apart: the rule ring would leave < 0.15 mm, the fab minimum fits
    lines, _ = grow_rings(near)
    assert RING_MIN_MM - 1e-3 <= ring_mm(lines[0].split("|")) < RING_RULE_MM
    touching = [_pad("1", 0, 50, 40), _pad("2", 50, 50, 40)]    # gap 0: it never grows toward the neighbour
    lines, notes = grow_rings(touching)
    assert lines == touching and notes
    npth = [_pad("1", 0, 50, 40), "PAD|2|88|0|0|0|0|120|0|0|0|40|40|1"]     # the neighbour's hole counts, not just its copper
    assert grow_rings(npth)[0][0] == npth[0]
