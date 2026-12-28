"""W17 (1/3): every placement warning is made with a structured kind (layout.WARNING_KINDS), and the Place answer carries the parallel
list `warning_items` [{kind, text}] next to the unchanged list of strings. Offline, synthetic fixtures."""
import ast
import copy
import json
import pathlib
import pickle
import re

import pytest

from altium import bridge, layout
from test_altium_layout_decap_xtal import FPS, OUT, _caps, _walled, part
from test_altium_place import _place_fakes
from test_r3_w24_records_regression import _doc, _parts

ROOT = pathlib.Path(__file__).resolve().parent.parent
KINDS = set(layout.WARNING_KINDS)


def _kinds(ws):
    return {w.kind for w in ws}


def test_the_kinds_are_one_fixed_set_and_the_page_mirrors_it_once():
    assert set(layout.WARNING_KINDS) == {"requirement", "needs_parts", "decap_distance", "regression", "holes", "unchecked", "chance", "other"}
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    m = re.search(r"const PV_WARN_KINDS = \[([^\]]*)\]", js)
    assert m, "previews.js must mirror the kinds once as PV_WARN_KINDS"
    assert set(re.findall(r"'([a-z_]+)'", m.group(1))) == KINDS


def test_a_warning_is_a_plain_string_with_a_kind_that_survives_copies_and_json():
    w = layout.Warn("regression", "C1 is worse")
    assert w == "C1 is worse" and isinstance(w, str) and w.kind == "regression"
    for c in (copy.copy(w), copy.deepcopy(w), pickle.loads(pickle.dumps(w)), list(dict.fromkeys([w]))[0]):
        assert c.kind == "regression" and c == "C1 is worse"
    assert json.loads(json.dumps([w])) == ["C1 is worse"]
    with pytest.raises(ValueError):
        layout.Warn("whatever", "x")


def test_warning_items_name_the_kind_and_call_a_plain_string_other():
    items = layout.warning_items([layout.Warn("holes", "h"), "plain", layout.Warn("requirement", "r")])
    assert items == [{"kind": "holes", "text": "h"}, {"kind": "other", "text": "plain"}, {"kind": "requirement", "text": "r"}]
    assert layout.warning_items(None) == []


def test_the_planner_makes_a_far_cap_error_a_requirement_and_a_bare_pin_a_decap_distance():
    parts, keep = _walled(None)
    plan = layout.plan_placement(parts + [part("C5", "C0402", ["+3V3", "GND"], value="100nF")], FPS, OUT, keep=keep)
    assert plan["warnings"] and all(isinstance(w, layout.Warn) for w in plan["warnings"])
    got = {w.kind for w in plan["warnings"] if w.startswith("placement error: ")}
    assert got == {"requirement"}
    bare = layout.plan_placement(parts + _caps((1, 2)), FPS, OUT, keep=keep)
    assert _kinds(bare["warnings"]) & {"decap_distance", "needs_parts"} and _kinds(bare["warnings"]) <= KINDS      # O6: "add N" (the BOM lacks them) is needs_parts


def test_a_far_crystal_and_a_connector_note_are_other():
    parts, keep = _walled(("OSC_IN", "OSC_OUT"))
    plan = layout.plan_placement(parts + [part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz")], FPS, OUT, keep=keep)
    ys = [w for w in plan["warnings"] if w.startswith("Y1 is ")]
    assert ys and _kinds(ys) == {"other"}


def test_the_read_back_checks_tag_decap_distance_regression_and_other():
    far = layout.decap_distance_warnings(_doc(40.0, 40.0), _parts())
    assert far and _kinds(far) <= KINDS and "requirement" in _kinds(far)
    reg = layout.regression_warnings({"C1": {"kind": "decap", "mm": 1.0, "ic": "U1", "pin": "1"}},
                                     {"C1": {"kind": "decap", "mm": 9.0, "ic": "U1", "pin": "1"}})
    assert reg and _kinds(reg) == {"regression"}
    assert _kinds(layout.verify_notices({"texts": None})) == {"other"}


def test_the_edge_requirement_notes_are_requirement_only_when_not_met():
    facts = {"on_board": ["J1"], "edge_parts": [{"ref": "J1", "side": "top"}]}
    assert bridge._edge_note({"refs": ["J1"], "side": "left"}, facts).kind == "requirement"
    assert bridge._edge_note({"refs": ["J1"], "side": "top"}, facts).kind == "chance"      # met by chance: information, not "not met"
    assert bridge._edge_note({"refs": ["J1"], "side": "top"}, {}).kind == "unchecked"       # not checked


def test_place_answer_has_warning_items_parallel_to_the_strings(tmp_path, monkeypatch):
    res, _ = _place_fakes(monkeypatch, tmp_path, [0.0, 0.0, 30.0, 25.0], texts=None)
    assert [i["text"] for i in res["warning_items"]] == list(res["warnings"]) and res["warnings"]
    assert {i["kind"] for i in res["warning_items"]} <= KINDS


def test_every_place_warning_append_in_the_placer_and_the_bridge_names_its_kind():
    """grep guard: a new `warnings.append(...)` of the placer / the place step that forgets the kind fails here."""
    def appends(path, funcs):
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
        bad = []
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef) and fn.name in funcs:
                for n in ast.walk(fn):
                    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "append"
                            and isinstance(n.func.value, ast.Name) and n.func.value.id == "warnings"):
                        a = n.args[0]
                        ok = isinstance(a, ast.Call) and getattr(a.func, "id", getattr(a.func, "attr", "")) == "Warn"
                        if not ok:
                            bad.append((fn.name, n.lineno))
        return bad
    assert appends("scripts/altium/layout.py", {"plan_placement"}) == []
    assert appends("scripts/altium/bridge.py", {"place_on", "_mechanical_parts"}) == []


def test_the_chat_summary_ranks_by_kind_not_by_words():
    """serve._warn_tail (the chat and the step buttons) orders by the kind a warning was made with: rewording a warning's text does not
    move it, and a JSON round trip (warning_items) keeps the order."""
    import json
    import serve
    plain = [layout.Warn("other", f"note {i}") for i in range(5)]
    for words in ("requirement not met: J1 on the left edge", "J1 must sit on the left edge (reworded)"):
        need = layout.Warn("requirement", words)
        chance = layout.Warn("chance", "met by chance, informs only")
        res = {"warnings": [chance] + plain + [need]}
        tail = serve._warn_tail(res)
        assert tail.startswith(f" (7 warnings: {words}; note 0; note 1; note 2")
        again = json.loads(json.dumps({"warnings": res["warnings"], "warning_items": layout.warning_items(res["warnings"])}))
        assert serve._warn_tail(again) == tail
    assert serve._warn_tail({"warnings": ["requirement not met: a", "b"]}) == " (2 warnings: requirement not met: a; b)"   # plain text: no word ranking
