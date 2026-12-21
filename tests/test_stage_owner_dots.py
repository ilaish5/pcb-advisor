"""A stage's dot shows only what that stage owns: the BOM's pins to check colour the BOM dot, never Outputs' (live finding 13/12)."""
import readiness
import stages
import store

PINS = {"id": "unverified_parts", "label": "14 part(s) with pins not checked against a datasheet", "count": 14, "state": "open", "page": "checks", "why": "U1"}
COSMETIC = {"id": "drc_cosmetic", "label": "2 cosmetic DRC violation(s)", "count": 2, "state": "open", "page": "pcb", "why": ""}


def _outputs(monkeypatch, items, why=""):
    monkeypatch.setattr(store, "manufacturing_warning", lambda p: "")
    monkeypatch.setattr(store, "manufacturing_block", lambda p: why)
    monkeypatch.setattr(store, "pins_warning", lambda p: "")
    monkeypatch.setattr(readiness, "summary", lambda p, b=None: {"ready": not items, "open": sum(i["count"] for i in items), "items": items, "drc": {}})
    monkeypatch.setattr(readiness, "board_state", lambda p: {"text": "", "kind": ""})
    monkeypatch.setattr(stages, "_order_zip_state", lambda p: "made")      # the zip for JLC has its own test (test_e2e_fixes_1221b)
    return stages.outputs_stage("x", {"exports": [{"name": "a.zip"}]})


def test_a_bom_pin_item_alone_leaves_outputs_clean_and_is_said_once_as_text(monkeypatch):
    st = _outputs(monkeypatch, [PINS])
    assert st["state"] == "clean" and st["open"] == 0 and st["severity"] == ""
    assert "waiting on DFM: 14 part(s)" in st["reason"]


def test_outputs_count_matches_what_it_names(monkeypatch):
    st = _outputs(monkeypatch, [PINS, COSMETIC])
    assert st["state"] == "issues" and st["severity"] == "warn" and st["open"] == 2
    assert "2 cosmetic" in st["reason"].split("waiting on")[0] and st["readiness"]["owned_open"] == 2


def test_one_bom_item_makes_only_the_bom_dot_amber():
    model = {"bom": [{"key": "R1", "refs": ["R1"], "supply": {}}]}
    bom = stages.bom_stage({"bom": []}, 14)
    assert bom["state"] == "not_started"          # no lines: nothing of the pins is said
    now = stages.derive_now({}, [stages._stage("bom", "issues", "Library built, 14 parts' pins to check", "warn", 14),
                                 stages._stage("sch", "clean"), stages._stage("pcb", "clean"), stages._stage("outputs", "clean")], 14)
    assert [n["page"] for n in now] == ["bom"] and now[0]["tone"] == "warn" and model


def test_a_real_blocker_still_blocks_downstream(monkeypatch):
    monkeypatch.setattr(stages, "_board_started", lambda p, m: True)
    monkeypatch.setattr(stages, "_gate_gaps", lambda p: {"open": [], "unlisted": [], "pads": [], "nopad": []})
    monkeypatch.setattr(stages, "_pcb_content", lambda p: (None, True))
    monkeypatch.setattr(stages, "_altium_linked", lambda p: True)
    st = _outputs(monkeypatch, [PINS], why="3 nets unrouted")
    assert st["state"] == "blocked" and st["severity"] == "bad"
