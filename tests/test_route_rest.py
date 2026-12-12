"""The rest run (route.plan_rest): the open nets of a kept plan get rip-up of their neighbours, a bigger budget, a named history and,
when they cannot be routed, a reason and the next step. Offline: no Altium."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import pad, rules, saved, two_nets_one_gap  # noqa: E402

from altium import layout, negotiate, route  # noqa: E402

BOX = [0.0, 0.0, 20.0, 14.0]


def boxed_in():
    """Two nets and a wall with a near gap and a far gap. B is shut in below the wall by a fixed lid (so the near gap is its only way);
    A may use either gap, and laid first it takes the near one: B cannot fit until A is moved."""
    doc = two_nets_one_gap()
    doc["pads"].append(pad("LID", "1", 4.0, 4.4, None, 8.0, 0.3))          # keeps B from rising anywhere but at the gap (x 8..12 is open)
    doc["pads"].append(pad("LID", "2", 16.0, 4.4, None, 8.0, 0.3))
    return doc


def kept_plan(doc, r, only=("A",)):
    res = negotiate.plan(doc, BOX, r, seconds=60, only=set(only))
    left = [n for n in ("A", "B") if n not in only]
    return dict(res, failed=[(n, "no way from R3-1 to R4-1") for n in left])


def test_the_rest_run_moves_a_neighbour_and_routes_the_open_net_and_says_so():
    doc, r = boxed_in(), rules()
    kept = kept_plan(doc, r)
    events = []
    res = route.plan_rest(doc, BOX, r, kept, seconds=60, progress=events.append)
    assert res["failed"] == [], res["failed"]
    assert sorted(res["routed"]) == ["A", "B"]
    assert route.violations(doc, res["items"], r, BOX) == []
    assert layout.unrouted(saved(doc, res)) == []
    texts = [e["event"]["text"] for e in events if "event" in e]
    assert any(t.startswith("B: retry 1 with rip-up of ") for t in texts), texts
    alone = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, fixed=[i for i in kept["items"] if i["net"] == "A"])
    assert [n for n, _ in alone["failed"]] == ["B"], "the fixture must need the rip-up of A"
    assert res["stats"]["rest"][0]["open_after"] == 0


def test_a_net_that_cannot_be_routed_ends_named_with_a_reason_and_a_next_step():
    doc, r = boxed_in(), rules()
    for k, (x, y, sx, sy) in enumerate([(13.3, 3.8, 0.3, 2.0), (14.7, 3.8, 0.3, 2.0), (14.0, 3.0, 2.0, 0.3), (14.0, 4.6, 2.0, 0.3)]):
        doc["pads"].append(pad("FENCE", str(k), x, y, None, sx, sy))          # R4 stands in a closed fence of parts: no track can leave it
    kept = {"items": [], "routed": [], "failed": [("B", "no way from R3-1 to R4-1")], "widths": {}, "width_problems": [], "planes": {}, "pour": None,
            "pairs": [], "stats": {"tracks": 0, "vias": 0, "ripped": 0, "nets": 2}}
    events = []
    res = route.plan_rest(doc, BOX, r, kept, seconds=60, only={"B"}, progress=events.append)
    names = [n for n, _ in res["failed"]]
    assert names == ["B"]
    why = res["failed"][0][1]
    assert "Next step" in why and "B" in why, why
    assert "retry" in " ".join(e["event"]["text"] for e in events if "event" in e)


def test_a_net_taken_off_when_the_plans_time_ended_keeps_a_search_of_its_own():
    doc, r = two_nets_one_gap(), rules()
    clock = route.Clock(0.0001, ceiling=0.0002)           # the clock has ended before the nets are even laid
    res = negotiate.plan(doc, BOX, r, seconds=60, clock=clock)
    assert not any("ran out of time" in why for _n, why in res["failed"]), res["failed"]
