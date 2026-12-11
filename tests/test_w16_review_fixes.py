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
