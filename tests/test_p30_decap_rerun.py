"""P30 (A44/A45): a re-placement keeps a decoupling cap that was within reach of its supply pin within reach (the offset it had from that pin
is tried first), and the reply names a cap's distance once (the planner's line and the read-back's line for the same cap are one problem).
Pure Python, offline (plan_placement, constraint_records, bridge._new_distance_lines)."""
import math

from altium import bridge, layout
from test_altium_layout_decap_xtal import FPS, OUT, at_of, mcu, pad_xy, part

NEAR = layout.DECAP_NEAR_MM + layout.DECAP_TOL_MM


def _parts(n_caps=6):
    return [mcu("+3V3")] + [part(f"C{i + 1}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(n_caps)]


def _saved(plan, parts):
    return {"pads": [{"ref": p["ref"], "name": q["num"], "x_mm": pad_xy(plan, parts, p["ref"], q["num"])[0],
                      "y_mm": pad_xy(plan, parts, p["ref"], q["num"])[1]} for p in parts for q in p["pins"]]}


def _mm(plan, parts, cap, pin):
    return math.dist(pad_xy(plan, parts, cap, "1"), pad_xy(plan, parts, "U1", pin))


def test_every_supply_pin_has_a_cap_within_3_mm_also_with_the_previous_records():
    """(i) 4 supply pins, 6 caps on the rail: each pin has a cap within 3 mm, first placement and re-placement alike."""
    parts = _parts()
    first = layout.plan_placement(parts, FPS, OUT)
    rec = layout.constraint_records(_saved(first, parts), parts)
    again = layout.plan_placement(parts, FPS, OUT, previous=rec)
    for plan in (first, again):
        assert not plan["errors"] and not plan["findings"], plan["findings"]
        for pin in ("1", "6", "11", "16"):
            assert min(_mm(plan, parts, c["ref"], pin) for c in parts[1:]) <= NEAR, pin


def test_a_cap_that_was_within_reach_keeps_its_offset_from_the_pin_in_a_re_placement():
    """(ii) the record says C1 stood 2.2 mm from pin 6 at (+2, +1): the new plan puts it there again, not at the nearest free place."""
    parts = _parts(1)
    off, gnd = [2.0, 1.0], [3.0, 1.0]
    rec = {"C1": {"kind": "decap", "mm": 2.24, "ic": "U1", "pin": "6", "off": off, "gnd": gnd}}
    plan = layout.plan_placement(parts, FPS, OUT, previous=rec)
    a, b = pad_xy(plan, parts, "C1", "1"), pad_xy(plan, parts, "U1", "6")
    assert (round(a[0] - b[0], 2), round(a[1] - b[1], 2)) == (2.0, 1.0)
    assert math.dist(a, b) <= NEAR


def test_the_record_offset_is_only_a_first_try_when_the_place_is_taken_the_cap_goes_elsewhere():
    """The recorded offset lies inside the MCU: the cap is not put there, it is still within 3 mm of the pin."""
    parts = _parts(1)
    rec = {"C1": {"kind": "decap", "mm": 0.3, "ic": "U1", "pin": "6", "off": [-3.0, 0.0], "gnd": [-2.0, 0.0]}}
    plan = layout.plan_placement(parts, FPS, OUT, previous=rec)
    assert not plan["errors"]
    assert min(_mm(plan, parts, "C1", p) for p in ("1", "6", "11", "16")) <= NEAR


def test_records_carry_the_offset_the_next_placement_tries():
    parts = _parts(2)
    plan = layout.plan_placement(parts, FPS, OUT)
    rec = layout.constraint_records(_saved(plan, parts), parts)
    c = rec["C1"]
    a, b = pad_xy(plan, parts, "C1", "1"), pad_xy(plan, parts, "U1", c["pin"])
    assert c["off"] == [round(a[0] - b[0], 3), round(a[1] - b[1], 3)] and len(c["gnd"]) == 2


def test_the_same_cap_is_one_line_though_the_pin_or_the_tenth_of_a_mm_differs():
    """(A44) the planner says C14 to the pin it chose; the read-back measures to the nearest pin: another pin / another tenth of a mm."""
    told = ["Y2 is 8.8 mm from U1 pin 4", "placement error: C14 is 5.3 mm from U6 pin 8 VCC; limit 3 mm"]
    found = ["C14 is 5.2 mm from U6 pin 7 VCC; limit 3 mm", "C9 is 4.1 mm from U6 pin 8 VCC; limit 3 mm", "C14 is 5.3 mm from U6 pin 8 VCC; limit 3 mm"]
    assert bridge._new_distance_lines(told, found) == ["C9 is 4.1 mm from U6 pin 8 VCC; limit 3 mm"]


def _stacked_records():
    """The last placement left pins 6, 11, 16 bare and put three caps beside pin 1 (each within 3 mm of it)."""
    return {"C1": {"kind": "decap", "mm": 2.0, "ic": "U1", "pin": "1", "off": [0.0, -2.0], "gnd": [1.0, -2.0]},
            "C2": {"kind": "decap", "mm": 2.8, "ic": "U1", "pin": "1", "off": [2.0, -2.0], "gnd": [3.0, -2.0]},
            "C3": {"kind": "decap", "mm": 2.8, "ic": "U1", "pin": "1", "off": [-2.0, -2.0], "gnd": [-1.0, -2.0]}}


def test_a_recorded_pin_does_not_keep_a_bare_pin_bare():
    """Review 1: 4 supply pins, 4 caps, the records stack three caps at pin 1: the re-plan still gives every pin a cap within 3 mm."""
    parts = _parts(4)
    plan = layout.plan_placement(parts, FPS, OUT, previous=_stacked_records())
    assert not plan["errors"] and not plan["findings"], plan["findings"]
    for pin in ("1", "6", "11", "16"):
        assert min(_mm(plan, parts, c["ref"], pin) for c in parts[1:]) <= NEAR, pin


def test_with_caps_to_spare_the_recorded_pin_is_kept():
    parts = _parts(6)
    plan = layout.plan_placement(parts, FPS, OUT, previous=_stacked_records())
    a, b = pad_xy(plan, parts, "C1", "1"), pad_xy(plan, parts, "U1", "1")
    assert (round(a[0] - b[0], 2), round(a[1] - b[1], 2)) == (0.0, -2.0)
    for pin in ("1", "6", "11", "16"):
        assert min(_mm(plan, parts, c["ref"], pin) for c in parts[1:]) <= NEAR, pin


def test_place_on_reads_the_previous_records_from_the_board_for_the_comparison_only(tmp_path, monkeypatch):
    """Review 2: place_on is given a record file without off/gnd (every file written so far) and a board with pad positions: the planner
    gets the records of the board, and the cap's offset from the board is tried first."""
    import json

    import altium.pcbdoc as pcbdoc
    parts = _parts(1)
    first = layout.plan_placement(parts, FPS, OUT, previous={"C1": {"kind": "decap", "mm": 2.24, "ic": "U1", "pin": "6",
                                                                   "off": [2.0, 1.0], "gnd": [3.0, 1.0]}})
    board = dict(_saved(first, parts), texts=[], tracks=[])           # the board as it stands: C1 at (+2, +1) from pin 6
    lib, pcb = tmp_path / "L.PcbLib", tmp_path / "B.PcbDoc"
    lib.write_bytes(b"x")
    pcb.write_bytes(b"pcb")
    (tmp_path / ".advisor-placement-records.json").write_text(json.dumps({"C1": {"kind": "decap", "mm": 2.0, "ic": "U1", "pin": "6"}}))
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": list(FPS.values())})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: None)
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: board)
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: ["pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 box_mil=0,0,2362,1575"])
    seen, real = {}, layout.plan_placement

    def spy(*a, **kw):
        seen.update(kw)
        out = real(*a, **kw)
        seen["plan"] = out
        return out
    monkeypatch.setattr(layout, "plan_placement", spy)
    try:
        bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, [dict(p, lib_ref=p["ref"]) for p in parts], replace=True)
    except Exception:            # noqa: BLE001  (only the planner's arguments and its plan are looked at)
        pass
    # W20: the planner is NOT started from the board on the table (a re-placement of the same BOM must give the same board); the records
    # of that board are only what the regression warning compares with
    assert not seen.get("previous") and not seen.get("poses")
    assert bridge._previous_records(pcb, parts, True)["C1"]["off"] == [2.0, 1.0]


def test_previous_records_fall_back_to_the_file_only_when_the_board_cannot_be_read(tmp_path, monkeypatch):
    import json

    import altium.pcbdoc as pcbdoc
    (tmp_path / ".advisor-placement-records.json").write_text(json.dumps({"C1": {"kind": "decap", "mm": 2.0, "ic": "U1", "pin": "6"}}))
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: (_ for _ in ()).throw(ValueError("unreadable")))
    assert bridge._previous_records(tmp_path / "B.PcbDoc", _parts(1), True)["C1"]["pin"] == "6"
    assert bridge._previous_records(tmp_path / "B.PcbDoc", _parts(1), False) == {}


def test_recorded_caps_on_one_pin_do_not_use_up_the_spare_caps():
    """Review 3/1: 4 supply pins, 5 caps, the records stack 3 caps at pin 1: the 2 caps left must not be all the 3 other pins get."""
    parts = _parts(5)
    plan = layout.plan_placement(parts, FPS, OUT, previous=_stacked_records())
    assert not plan["errors"] and not plan["findings"], plan["findings"]
    for pin in ("1", "6", "11", "16"):
        assert min(_mm(plan, parts, c["ref"], pin) for c in parts[1:]) <= NEAR, pin


def test_the_ic_is_tried_where_it_stood_so_the_recorded_cap_spot_holds():
    """Review 3/2: the planner's own pose for the MCU (the middle) blocks the recorded spot of C1; with the previous pose the MCU stands where
    it stood and C1 is at its old offset from pin 1 again."""
    parts = _parts(1)
    cx, cy = (lambda p: (p["x"], p["y"]))(at_of(layout.plan_placement(parts, FPS, OUT))["U1"])
    keepout = [[cx - 3.75, cy - 9.0, cx - 0.75, cy - 6.0]]               # on the recorded spot when the MCU is in the middle
    rec = {"C1": {"kind": "decap", "mm": 2.0, "ic": "U1", "pin": "1", "off": [0.0, -2.0], "gnd": [1.0, -2.0]}}

    def offset(plan):
        a, b = pad_xy(plan, parts, "C1", "1"), pad_xy(plan, parts, "U1", "1")
        return round(a[0] - b[0], 2), round(a[1] - b[1], 2)
    rules = {"keepouts": keepout}
    blind = layout.plan_placement(parts, FPS, OUT, rules=rules, previous=rec)
    assert offset(blind) != (0.0, -2.0)                                  # the offset alone does not hold when the MCU moved
    plan = layout.plan_placement(parts, FPS, OUT, rules=rules, previous=rec, poses={"U1": (15.0, 25.0, 0)})
    assert (at_of(plan)["U1"]["x"], at_of(plan)["U1"]["y"]) == (15.0, 25.0)
    assert offset(plan) == (0.0, -2.0) and _mm(plan, parts, "C1", "1") <= NEAR


def test_a_previous_pose_that_is_not_free_is_given_up(tmp_path):
    parts = _parts(1)
    rec = {"C1": {"kind": "decap", "mm": 2.0, "ic": "U1", "pin": "1", "off": [0.0, -2.0], "gnd": [1.0, -2.0]}}
    plan = layout.plan_placement(parts, FPS, OUT, previous=rec, poses={"U1": (-50.0, 20.0, 0)})        # outside the board
    assert not plan["errors"] and 0 < at_of(plan)["U1"]["x"] < 60


def test_the_worse_check_compares_with_the_records_the_planner_had(tmp_path, monkeypatch):
    """Review 3/3: the record file is only the fallback; with records from the board, the file is not what the new placement is compared with."""
    import json

    import altium.pcbdoc as pcbdoc
    parts = _parts(1)
    first = layout.plan_placement(parts, FPS, OUT)
    board = dict(_saved(first, parts), texts=[], tracks=[], components=[])
    lib, pcb = tmp_path / "L.PcbLib", tmp_path / "B.PcbDoc"
    lib.write_bytes(b"x")
    pcb.write_bytes(b"pcb")
    here = layout.constraint_records(board, parts)["C1"]["mm"]
    (tmp_path / ".advisor-placement-records.json").write_text(json.dumps({"C1": {"kind": "decap", "mm": 0.1, "ic": "U1", "pin": "1"}}))
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": list(FPS.values())})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: None)
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: board)
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: ["pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 box_mil=0,0,2362,1575"])
    res = bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, [dict(p, lib_ref=p["ref"]) for p in parts], replace=True)
    assert here > 0.1 and not [w for w in res["warnings"] if "worse for it" in w]      # the stale file (0.1 mm) would have said "worse"


def test_a_cap_that_stood_within_reach_keeps_the_nearest_place_when_other_caps_want_it_too():
    """(A49) the record puts C6 on the place nearest to a supply pin (the place the other caps want first, C6 has the longest candidate
    list so it chose last and lost it): C6 is kept where it was (it was 2.0 mm from its pin, and the re-placement said 'worse for it')."""
    parts = _parts(6)
    first = layout.plan_placement(parts, FPS, OUT)
    taken = layout.constraint_records(_saved(first, parts), parts)
    for source in ("C1", "C2"):
        rec = {"C6": dict(taken[source])}
        plan = layout.plan_placement(parts, FPS, OUT, previous=rec)
        now = layout.constraint_records(_saved(plan, parts), parts)
        assert now["C6"]["pin"] == rec["C6"]["pin"] and now["C6"]["off"] == rec["C6"]["off"], (source, now["C6"])
        assert not layout.regression_warnings(rec, now)
        assert not plan["errors"] and not plan["findings"], plan["findings"]


def test_a_record_at_another_ic_does_not_protect_the_cap_at_a_pin_with_the_same_number():
    """(review) C4 stood at U2 pin 1 and C1 at U1 pin 1, at the same offset: a record of another IC is no place C4 held at U1 (prior_entry
    gives none), so it is not a kept cap there and does not push C1 out of the place C1 really had."""
    u2 = dict(mcu("+3V3"), ref="U2")
    parts = [mcu("+3V3"), u2] + [part(f"C{i + 1}", "C0402", ["+3V3", "GND"], value="47nF" if i == 3 else "100nF") for i in range(4)]
    x = {"kind": "decap", "mm": 2.0, "off": [0.0, -2.0], "gnd": [1.0, -2.0]}
    rec = {"C1": dict(x, ic="U1", pin="1"), "C4": dict(x, ic="U2", pin="1")}
    plan = layout.plan_placement(parts, FPS, [0, 0, 80, 60], previous=rec)
    a, b = pad_xy(plan, parts, "C1", "1"), pad_xy(plan, parts, "U1", "1")
    assert (round(a[0] - b[0], 2), round(a[1] - b[1], 2)) == (0.0, -2.0)
    now = layout.constraint_records(_saved(plan, parts), parts)
    assert not layout.regression_warnings(rec, now), now


def test_a_kept_cap_does_not_take_the_place_the_crystal_needs_to_stay_within_its_limit():
    """(review) kept caps stood beside pin 16, on the crystal's best places: the crystal still gets its places (the crystal's limit is the
    harder one), it is no farther from the oscillator pins than without records."""
    from test_altium_layout_decap_xtal import part as mk
    parts = [mcu(osc=("OSC_IN", "OSC_OUT")), mk("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz"),
             mk("C20", "C0402", ["OSC_IN", "GND"], value="12pF"), mk("C21", "C0402", ["OSC_OUT", "GND"], value="12pF")]
    parts += [mk(f"C{i + 1}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(4)]
    base = layout.plan_placement(parts, FPS, OUT)["crystals"][0]["max_mm"]
    for dx, dy in ((-2.5, 1.0), (-2.0, 1.0), (-2.0, 2.0)):
        rec = {c: {"kind": "decap", "mm": round(math.hypot(dx, dy + k), 2), "ic": "U1", "pin": "16", "off": [dx, dy + k], "gnd": [dx - 1.0, dy + k]}
               for c, k in (("C1", 0.0), ("C2", 1.2))}
        plan = layout.plan_placement(parts, FPS, OUT, previous=rec)
        assert plan["crystals"][0]["max_mm"] <= base + 0.1, (dx, dy, plan["crystals"][0]["max_mm"], base)
