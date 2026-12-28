"""W32: no rule is dropped silently, the form offers only kinds Apply writes, and an unplated hole carries its own keep-out ring."""
import json
import math
import random
import string

import partlib_generate as gen
import rule_kinds
import serve
import stages
import store
from altium import bridge


def extra(kind, name="R1"):
    return {"name": name, "kind": kind, "scope1": "All", "scope2": "All", "values": {"gap": "10mil"}, "enabled": True}


def test_the_form_offers_only_what_apply_writes():
    offered = {k["kind"] for k in rule_kinds.form_kinds()}
    assert offered and offered <= set(bridge.RULE_PROPS)
    refused = {k["kind"] for k in rule_kinds.refused_kinds()}
    assert {"PlaneClearance"} <= refused and "DiffPairsRouting" in set(bridge.RULE_PROPS) and offered | refused == set(rule_kinds.KINDS)


def test_an_exported_but_unwritable_rule_is_marked_on_its_row_and_stays_in_the_rul():
    row = {"name": "M3_Holes_Plane_Gap", "kind": "PlaneClearance", "scope1": "All", "scope2": "All", "values": {"gap": "0.5mm"}, "enabled": True}
    assert rule_kinds.record_for(row)                       # it is in the downloaded .RUL
    assert not rule_kinds.mark_skipped([row])[0].get("skipped")
    why = rule_kinds.mark_skipped([row], board=True)[0]["skipped"]
    assert "PlaneClearance" in why and "board" in why
    assert serve._marked([row])[0]["skipped"] == why


def test_a_random_unsupported_kind_is_never_silent(empty):
    kind = "Kind" + "".join(random.SystemRandom().choice(string.ascii_letters) for _ in range(8))
    rows = [extra(kind, "Rrand")]
    assert kind in rule_kinds.mark_skipped(rows, board=True)[0]["skipped"]
    (store.pdir(empty) / "rules.json").write_text(json.dumps(rows), encoding="utf-8")
    st = stages.rules_stage(empty)
    assert st["state"] == "issues" and "Rrand" in st["reason"]


def test_every_skipped_rule_is_said_with_its_own_reason():
    res = {"created": [], "updated": [], "unconfirmed": [], "message": "",
           "skipped": [{"name": "A", "kind": "x", "why": "first reason"}, {"name": "B", "kind": "y", "why": "second reason"}]}
    for text in (serve.import_rules_summary(res), " ".join(serve.rules_warnings(res))):
        assert "A (first reason)" in text and "B (second reason)" in text


def test_the_mounting_hole_ring_keeps_copper_02_mm_from_the_wall():
    for dia in (random.SystemRandom().uniform(1.0, 6.0), 3.2):
        spec = gen.mounting_hole(dia)
        ring = [l.split("|") for l in spec["lines"] if l.startswith("ARC|") and l.endswith("Keep-Out Layer")]
        assert len(ring) == 1
        radius, width = float(ring[0][3]), float(ring[0][6])
        mil = 25.4 / 1000
        inner = (radius - width / 2) * mil
        assert math.isclose(inner - round(dia, 3) / 2, 0.2, abs_tol=0.002), (dia, inner)
