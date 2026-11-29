"""W25: a keep-out requirement needs keep-out objects and no copper on any copper layer, whoever owns it; the agent cannot remove a
requirement whose check fails unless the student asked."""
import random

import pytest

import constraints
from altium import layout
import store
from checks import requirements

OUT = [0, 0, 40, 30]
RECT = [30, 0, 40, 10]


def items():
    return constraints.validate({"items": [{"id": "ko_br", "kind": "keepout", "rect_mm": RECT, "status": "confirmed"}]})["items"]


def keepout_region():
    return {"layer": 56, "keepout": True, "in_component": True, "kind": 0, "points_mm": [(30, 0), (40, 0), (40, 10), (30, 10)]}


def board(monkeypatch, **extra):
    monkeypatch.setattr(layout, "real_boxes", lambda doc: {})
    doc = {k: [] for k in ("components", "drilled_pads", "tracks", "arcs", "vias", "fills", "regions", "pads", "polygons")}
    doc["regions"] = [keepout_region()]
    doc.update(extra)
    return doc


def row(doc):
    return next(r for r in requirements.measure(doc, OUT, items())["requirements"] if r["id"] == "ko_br")


def test_a_keepout_object_and_no_copper_is_met(monkeypatch):
    assert row(board(monkeypatch))["status"] == "met"


def test_without_a_keepout_object_it_is_violated(monkeypatch):
    got = row(board(monkeypatch, regions=[]))
    assert got["status"] == "violated" and "no keep-out object" in got["measured"]


def test_the_27_11_shape_a_top_copper_region_is_violated(monkeypatch):
    top = dict(keepout_region(), layer=1, keepout=False)
    got = row(board(monkeypatch, regions=[top]))
    assert got["status"] == "violated" and "copper region" in got["measured"]


@pytest.mark.parametrize("kind", ["track", "arc", "via", "fill", "region", "pour", "pad"])
@pytest.mark.parametrize("owned", [False, True])
def test_random_copper_in_a_random_place_of_the_keepout_is_violated(monkeypatch, kind, owned):
    rnd = random.SystemRandom()
    x, y = rnd.uniform(31, 38), rnd.uniform(1, 8)
    layer = rnd.choice([1, 2, 3, 32, rnd.randint(1, 32)])
    sq = [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)]
    extra = {
        "track": {"tracks": [{"layer": layer, "x1_mm": x, "y1_mm": y, "x2_mm": x + 1, "y2_mm": y, "width_mm": 0.2, "in_component": owned}]},
        "arc": {"arcs": [{"layer": layer, "cx_mm": x, "cy_mm": y, "r_mm": 0.8, "a1": 0, "a2": 0, "width_mm": 0.2, "in_component": owned}]},
        "via": {"vias": [{"x_mm": x, "y_mm": y, "dia_mm": 0.6}]},
        "fill": {"fills": [{"layer": layer, "x1_mm": x, "y1_mm": y, "x2_mm": x + 1, "y2_mm": y + 1, "in_component": owned}]},
        "region": {"regions": [keepout_region(), {"layer": layer, "kind": 0, "keepout": False, "points_mm": sq, "in_component": owned}]},
        "pour": {"regions": [keepout_region(), {"layer": layer, "kind": 0, "keepout": False, "points_mm": sq, "polygon": True}]},
        "pad": {"pads": [{"x_mm": x, "y_mm": y, "sx_mm": 1, "sy_mm": 1, "ref": "J1" if owned else "R9", "name": "1"}]},
    }[kind]
    assert row(board(monkeypatch, **extra))["status"] == "violated", (kind, owned, layer, x, y)


def test_silk_and_keepout_layer_objects_are_not_copper(monkeypatch):
    tracks = [{"layer": l, "x1_mm": 31, "y1_mm": 5, "x2_mm": 38, "y2_mm": 5, "width_mm": 0.2} for l in (33, 34, 56)]
    assert row(board(monkeypatch, tracks=tracks))["status"] == "met"


# ------------------------------------------------------------------ the requirement cannot be removed to pass

@pytest.fixture
def proj(monkeypatch, tmp_path):
    state = {"idea": {"constraints": {"version": 1, "items": items()}}, "status": "violated"}
    monkeypatch.setattr(store, "load_idea_working", lambda p: dict(state["idea"]))
    monkeypatch.setattr(store, "save_idea_draft", lambda p, idea: state.update(idea=idea))
    monkeypatch.setattr(constraints, "requirement_rows", lambda p, idea=None: [{"id": "ko_br", "status": state["status"]}])
    monkeypatch.setattr(constraints, "load_facts", lambda p: None)
    return state


def act(op, last_user="make the route pass", said=None, item=None):
    a = {"type": "idea.constrain", "op": op, "item": item or {"id": "ko_br"}}
    if said:
        a["student_said"] = said
    return constraints._idea_constrain("p", a, {"last_user": last_user})


def left(state):
    return [i["id"] for i in state["idea"]["constraints"]["items"]]


@pytest.mark.parametrize("last_user,said", [
    ("make the route pass", None), ("make the route pass", "make the route pass"), ("make the route pass", "remove requirement ko_br"),
    ("don't remove the keep-out, just fix it", "remove the keep-out"), ("remove the silk text on U1", "remove the silk text"),
    ("אל תמחק את הדרישה", "תמחק את הדרישה")])
def test_the_agent_cannot_remove_or_weaken_a_failing_requirement(proj, last_user, said):
    for op, item in (("remove", None), ("update", {"id": "ko_br", "rect_mm": [30, 0, 31, 1]})):
        with pytest.raises(ValueError, match="failing its check"):
            act(op, last_user, said, item)
    assert left(proj) == ["ko_br"] and proj["idea"]["constraints"]["items"][0]["rect_mm"] == RECT


@pytest.mark.parametrize("words", ["remove requirement ko_br", "please delete the keep-out in the corner", "תמחק את הדרישה ko_br"])
def test_the_student_asking_removes_it(proj, words):
    act("remove", words, words)
    assert left(proj) == []


def test_a_requirement_that_does_not_fail_is_the_agents_to_propose_away(proj):
    proj["status"] = "met"
    act("remove")
    assert left(proj) == []


def test_a_stale_violated_measurement_still_protects(proj, monkeypatch):
    proj["status"] = "unverifiable"
    monkeypatch.setattr(constraints, "load_facts", lambda p: {"stale": True, "requirements": [{"id": "ko_br", "status": "violated"}]})
    with pytest.raises(ValueError):
        act("remove")
