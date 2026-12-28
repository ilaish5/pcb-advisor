"""W16 review findings 1-3 (placer role parts): the extra reach for a pin hidden in its connector body, the "was N mm" line, the
wording of the limit. Generic synthetic fixtures, pure Python."""
from altium import layout
from test_placer_role_parts import _esd_parts


def _esd():
    parts = _esd_parts()
    parts[2]["bom_role"] = "USB ESD protection"
    return parts


def _rect(pos, half):
    return lambda r, n: ([pos[r, str(n)][0] - half[0], pos[r, str(n)][1] - half[1],
                          pos[r, str(n)][0] + half[0], pos[r, str(n)][1] + half[1]] if (r, str(n)) in pos else None)


def _findings(pos, box, half):
    return layout.role_near_findings(_esd(), lambda r, n: pos.get((r, str(n))), box.get, _rect(pos, half))


# ---- finding 1: an edge pad of a plain connector is not hidden ----
def test_an_edge_pad_of_a_plain_connector_gets_no_extra_reach():
    pos = {("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (6.0, 0), ("U2", "6"): (7.0, 0)}
    box = {"J1": [-0.6, -1.27, 0.6, 1.27]}        # the body hugs the pad, which sits on the end of the row
    assert [f["ref"] for f in _findings(pos, box, (0.5, 1.27))] == ["U2"]


def test_a_pad_deep_in_the_body_still_gets_the_reach():
    pos = {("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (8.0, 0), ("U2", "6"): (9.0, 0)}
    assert _findings(pos, {"J1": [-5, -5, 5, 5]}, (0.25, 0.6)) == []


# ---- finding 2: the previous number is only compared with the same target ----
def test_no_was_line_when_the_previous_record_names_another_part_or_pin():
    new = {"C17": {"mm": 22.0, "ic": "J2", "pin": "1"}}
    assert layout.regression_warnings({"C17": {"mm": 3.0, "ic": "U1", "pin": "1"}}, new) == []
    assert layout.regression_warnings({"C17": {"mm": 3.0, "ic": "J2", "pin": "4"}}, new) == []
    assert len(layout.regression_warnings({"C17": {"mm": 3.0, "ic": "J2", "pin": "1"}}, new)) == 1


# ---- finding 3: the text states the limit that was applied ----
def test_esd_text_states_the_limit_actually_applied():
    flat = _findings({("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (9.0, 0), ("U2", "6"): (10.0, 0)},
                     {"J1": [-0.6, -1.27, 0.6, 1.27]}, (0.5, 1.27))[0]["text"]
    assert "(limit 5 mm, this tool's threshold)" in flat and "the pin lies inside" not in flat      # depth 0: the text is as before
    deep = _findings({("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (12.0, 0), ("U2", "6"): (13.0, 0)},
                     {"J1": [-2.05, -5, 5, 5]}, (0.25, 0.6))[0]["text"]
    assert "(limit 5 mm + 1.8 mm: the pin lies inside the connector body" in deep, deep


def _conn_cap():
    from test_placer_role_parts import mcu, part
    parts = [mcu({1: "+3V3", 6: "+3V3"}), part("J1", "HDR", ["+3V3", "GND"], ["VCC", "GND"]), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts[2]["bom_role"] = "J1 supply"
    return parts


def test_connector_cap_text_states_the_limit_actually_applied():
    pos = {("U1", "1"): (60, 0), ("J1", "1"): (0, 0), ("C1", "1"): (12.0, 0), ("C1", "2"): (13.0, 0)}
    xy = lambda r, n: pos.get((r, str(n)))
    flat = layout.role_near_findings(_conn_cap(), xy)[0]["text"]
    assert "(limit 5 mm, this tool's threshold)" in flat and "the pin lies inside" not in flat
    deep = layout.role_near_findings(_conn_cap(), xy, {"J1": [-2.05, -5, 5, 5]}.get, _rect(pos, (0.25, 0.6)))[0]["text"]
    assert "(limit 5 mm + 1.8 mm: the pin lies inside the connector body" in deep, deep


def test_longer_limit_text_keeps_the_ledger_key_and_kind():
    import ledger
    a = ("D1 is 14.0 mm from J2 pin 3 (net DP); an ESD part belongs next to the connector on the connector-to-IC data path "
         "(limit 5 mm, this tool's threshold)")
    b = a.replace("(limit 5 mm,", "(limit 5 mm + 1.8 mm: the pin lies inside the connector body;")
    c = ("C4 is 14.0 mm from J1 (its BOM role names it); place it next to the connector "
         "(limit 5 mm + 1.8 mm: the pin lies inside the connector body; this tool's threshold)")
    assert ledger.placement_key(a) == ledger.placement_key(b) and ledger.placement_key(b)[1] == "esd"
    assert ledger.placement_key(c)[1] == "connector" and ledger.placement_key(c)[2] == ["C4"]
