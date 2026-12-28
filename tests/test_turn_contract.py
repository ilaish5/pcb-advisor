"""F1: the turn contract. The server checks the agent's turn before it is applied and sends it back once; it never loops and never blocks."""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import turn_effects as te  # noqa: E402

BUTTON = "Draw the schematic from the approved parts."


def _card(line, role, refs, reason=""):
    return {"type": "bom.propose", "line": line, "changes": {"role": role, "refs": refs}, "reason": reason}


# ---- asked to act, only talked
def test_a_button_request_with_no_action_is_a_finding():
    assert te.check_only_talked(BUTTON, True, False, {"reply": "I will draw it.", "actions": []})


def test_a_button_request_with_only_a_tracked_step_is_a_finding():
    found = te.check_only_talked(BUTTON, True, False, {"actions": [{"type": "ledger.track", "text": "draw"}]})
    assert found and "ledger.track" in found[0]


def test_an_action_or_a_question_to_the_student_is_acting():
    assert te.check_only_talked(BUTTON, True, False, {"actions": [{"type": "netlist.write"}]}) == []
    assert te.check_only_talked(BUTTON, True, False, {"actions": [{"type": "chat.ask", "question": "Which sheet?"}]}) == []


def test_typed_text_a_review_turn_and_a_generated_question_are_not_judged():
    talk = {"reply": "It is fine.", "actions": []}
    assert te.check_only_talked(BUTTON, False, False, talk) == []                      # the student typed it
    assert te.check_only_talked(BUTTON, True, True, talk) == []                        # a chip / review turn only answers
    assert te.check_only_talked("What is wrong in sheet 01 and how do I fix it?", True, False, talk) == []


# ---- count
def test_a_card_whose_text_counts_more_parts_than_its_refs_is_a_finding():
    res = {"actions": [_card("cap-load", "the two load caps of the crystal", ["C1"])]}
    found = te.check_counts(res)
    assert len(found) == 1 and "cap-load" in found[0]


def test_a_card_with_the_right_count_or_without_role_and_refs_is_not_judged():
    assert te.check_counts({"actions": [_card("cap-load", "the two load caps of the crystal", ["C1", "C2"])]}) == []
    assert te.check_counts({"actions": [{"type": "bom.propose", "line": "x", "changes": {"mpn": "ABC"}}]}) == []
    assert te.check_counts({"actions": [{"type": "bom.propose", "line": "x", "changes": {"role": "the two load caps"}}]}) == []
    assert te.check_counts({"actions": "junk"}) == []


def test_the_count_check_agrees_with_the_card_warning_the_store_writes():
    import qty_text
    import role_refs
    role, refs = "the two load caps of the crystal", ["C1"]
    stored = role_refs.count_warning("l", role, "", refs, []) or qty_text.warning(role, "", refs)
    assert bool(stored) == bool(te.check_counts({"actions": [_card("l", role, refs)]}))


# ---- one re-run, never a loop, never a block
def _runner(results):
    calls = []

    def rerun(note):
        calls.append(note)
        r = results[len(calls) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    return calls, rerun


def _check(res):
    return te.contract_findings(BUTTON, True, False, res)


def test_a_turn_that_passes_is_not_rerun():
    first = {"reply": "Done.", "actions": [{"type": "netlist.write"}]}
    calls, rerun = _runner([])
    assert te.run_contract(first, _check, rerun) == (first, [], False) and calls == []


def test_fail_then_pass_reruns_once_and_shows_the_second_turn_without_a_note():
    first = {"reply": "I will.", "actions": [], "seconds": 2}
    second = {"reply": "Drawn.", "actions": [{"type": "netlist.write"}], "seconds": 3}
    calls, rerun = _runner([second])
    res, still, reran = te.run_contract(first, _check, rerun)
    assert res is second and still == [] and reran and len(calls) == 1
    assert "no action" in calls[0] and calls[0].startswith("[") and res["seconds"] == 5.0


def test_fail_twice_reruns_exactly_once_and_the_turn_still_shows():
    first, second = {"reply": "I will.", "actions": []}, {"reply": "I really will.", "actions": []}
    calls, rerun = _runner([second, {"reply": "never asked"}])
    res, still, reran = te.run_contract(first, _check, rerun)
    assert res is second and still and reran and len(calls) == 1


def test_a_rerun_that_raises_errors_or_is_cut_keeps_the_first_turn():
    first = {"reply": "I will.", "actions": []}
    for bad in (RuntimeError("engine down"), {"reply": "x", "error": True}, {"reply": "half", "partial": True}, None):
        calls, rerun = _runner([bad])
        res, still, reran = te.run_contract(first, _check, rerun)
        assert res is first and still and reran and len(calls) == 1


def test_a_turn_the_engine_did_not_finish_cleanly_is_never_rerun():
    for first in ({"reply": "x", "error": True, "actions": []}, {"partial": True, "actions": []}, {"actions": [], "parse_refused": ["bad json"]},
                  {"actions": [], "denied": [{"tool": "Bash"}]}, None):
        calls, rerun = _runner([])
        assert te.run_contract(first, _check, rerun) == (first, [], False) and calls == []


def test_a_broken_check_never_costs_the_turn():
    assert te.contract_findings(BUTTON, True, False, {"actions": [{"type": "bom.propose", "line": "x", "changes": {"role": object(), "refs": 5}}]}) == []


def test_the_repair_note_and_the_quiet_line():
    note = te.repair_note(["card for line a: short"])
    assert "card for line a: short" in note and note.endswith("]\n\n")
    assert te.contract_line("en") != te.contract_line("he") and "\n" not in te.contract_line("en")


def test_the_contract_names_no_part_net_or_board():
    import inspect
    import re
    src = "".join(inspect.getsource(f) for f in (te.check_only_talked, te.check_counts, te.contract_findings, te.run_contract, te.repair_note))
    assert not re.search(r"\b(?:[RCUQJY]\d+|STM32|ESP32|GND|VDD|\+3V3)\b", src)


# ---- the server's wrapper
def test_serve_wrapper_keeps_both_runs_tool_calls_and_skips_a_stopped_turn(monkeypatch):
    import serve
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [])
    first = {"reply": "I will.", "actions": [], "usage": {"calls": [{"tool": "Read", "n": 1}]}}
    second = {"reply": "Drawn.", "actions": [{"type": "netlist.write"}], "usage": {"calls": [{"name": "Read", "n": 2}]}}
    res, still = serve._turn_contract("p", first, BUTTON, True, False, threading.Event(), lambda note: second)
    assert res is second and still == [] and [c["n"] for c in res["usage"]["calls"]] == [1, 2]
    stop = threading.Event()
    stop.set()
    assert serve._turn_contract("p", first, BUTTON, True, False, stop, lambda note: 1 / 0) == (first, [])


def test_serve_wrapper_with_an_unknown_first_run_marks_the_calls_unknown(monkeypatch):
    import serve
    first = {"reply": "I will.", "actions": []}
    second = {"reply": "Drawn.", "actions": [{"type": "netlist.write"}], "usage": {"calls": []}}
    res, _ = serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: second)
    assert serve._guard_calls(res) == serve.tool_guard.UNKNOWN


def test_serve_wrapper_never_raises(monkeypatch):
    import serve
    monkeypatch.setattr(serve.turn_effects, "run_contract", lambda *a: 1 / 0)
    first = {"reply": "x", "actions": []}
    assert serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: first) == (first, [])


def test_a_button_text_that_allows_a_reply_in_words_is_not_an_action_request():
    for t in ("Check the part. Or tell me exactly what to change.", "If it is fine, say so."):
        assert te.check_only_talked(t, True, False, {"reply": "Fine.", "actions": []}) == []


def test_the_second_turn_is_not_judged_on_acting():
    talk = {"reply": "No action possible.", "actions": []}
    assert te.contract_findings(BUTTON, True, False, talk)
    assert te.contract_findings(BUTTON, True, False, talk, second=True) == []
    first = {"reply": "I will.", "actions": []}
    calls, rerun = _runner([talk])
    res, still, reran = te.run_contract(first, _check, rerun, lambda r: te.contract_findings(BUTTON, True, False, r, second=True))
    assert res is talk and still == [] and reran


def test_serve_wrapper_does_not_rerun_after_a_write(monkeypatch):
    import serve
    first = {"reply": "I will.", "actions": [], "usage": {"calls": [{"tool": "Write"}]}}
    assert serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: 1 / 0) == (first, [])


def test_serve_wrapper_marks_calls_unknown_when_the_rerun_fails(monkeypatch):
    import serve
    first = {"reply": "I will.", "actions": [], "usage": {"calls": [{"tool": "Read"}]}}
    res, still = serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: 1 / 0)
    assert res is first and still and serve._guard_calls(res) == serve.tool_guard.UNKNOWN


# ---- completeness and swap
def _xtal(refs):
    return {"key": "xt", "refs": refs, "role": "crystal", "value": "8MHz crystal"}


def test_a_crystal_card_without_two_load_caps_is_a_finding_but_an_old_gap_is_not():
    res = {"actions": [{"type": "bom.propose", "line": "xt", "changes": {"refs": ["Y1"], "role": "crystal", "value": "8MHz crystal"}}]}
    found = te.check_complete(res, [])
    assert found and "crystal" in found[0]
    caps = {"key": "cl", "refs": ["C1", "C2"], "role": "needed: crystal load caps"}
    assert te.check_complete(res, [caps]) == []
    assert te.check_complete({"actions": [_card("cl", "decoupling", ["C9"])]}, [_xtal(["Y1"])]) == []        # the gap was there before the turn


def test_a_decap_gap_the_cards_leave_is_a_finding():
    res = {"actions": [{"type": "bom.propose", "line": "u1", "changes": {"refs": ["U1"], "kind": "ic"}}]}
    gaps = lambda lines: ["U1: VDD 100 nF"] if any(l.get("key") == "u1" for l in lines) else []     # noqa: E731
    assert te.check_complete(res, [], gaps)
    assert te.check_complete({"actions": []}, [], gaps) == []


def test_a_narrowed_gap_is_progress_not_a_new_gap():
    res = {"actions": [{"type": "bom.propose", "line": "cl", "changes": {"refs": ["C1"], "role": "needed: crystal load caps"}}]}
    assert te.check_complete(res, [_xtal(["Y1"])]) == []                  # 0 -> 1 load cap of 2: narrowed
    decap = lambda lines: [("U1|bulk", "U1: bulk")] + ([] if any(l.get("key") == "x" for l in lines) else [("U1|100nF", "U1: 100nF")])   # noqa: E731
    have = [{"key": "u1", "refs": ["U1"]}]
    add = {"type": "bom.propose", "line": "x", "changes": {"refs": ["C5"], "role": "decoupling"}}
    assert te.check_complete({"actions": [add]}, have, decap) == []


def test_qty_without_refs_counts_as_that_many_load_caps():
    import role_refs
    card = {"type": "bom.propose", "line": "cl", "changes": {"qty": 2, "role": "crystal load caps"}}
    assert role_refs.crystal_counts(role_refs.apply_cards([_xtal(["Y1"])], [card])) == (1, 2)
    assert te.check_complete({"actions": [card]}, [_xtal(["Y1"])]) == []
    he = {"type": "bom.propose", "line": "cl", "changes": {"qty": 2, "role": "\u05e7\u05d1\u05dc\u05d9 \u05e2\u05d5\u05de\u05e1"}}
    assert te.check_complete({"actions": [he]}, [_xtal(["Y1"])]) == []
    xt = {"type": "bom.propose", "line": "cl", "changes": {"qty": 2, "role": "XTAL caps"}}
    assert te.check_complete({"actions": [xt]}, [_xtal(["Y1"])]) == []


def test_qty_load_caps_under_any_key_are_counted():
    import role_refs
    card = {"type": "bom.propose", "line": "load_caps", "changes": {"qty": 2, "role": "crystal load caps"}}
    assert role_refs.crystal_counts(role_refs.apply_cards([_xtal(["Y1"])], [card])) == (1, 2)
    assert te.check_complete({"actions": [card]}, [_xtal(["Y1"])]) == []


def test_a_group_ref_gap_is_keyed_by_single_ic_refs_without_the_count(monkeypatch):
    import serve
    import bom_decoupling
    seen = []
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [])
    monkeypatch.setattr(serve.store, "bom", lambda p, write=False: [])
    monkeypatch.setattr(bom_decoupling, "review", lambda p, lines: {"rows": [{"ref": "U1, U2", "status": "missing", "missing": ["100 nF", "10 uF"]}]})
    import turn_effects
    monkeypatch.setattr(turn_effects, "contract_findings", lambda t, g, rv, r, rows, second=False, ls=(), decap=None: seen.extend(decap(ls)) or [])
    serve._turn_contract("p", {"actions": [{"type": "bom.propose", "line": "n", "changes": {"refs": ["U1", "U2"], "kind": "ic"}}]}, "x", False, False, None, lambda n: None)
    assert [g[0] for g in seen] == ["U1", "U2"]          # the key is the IC ref alone (a third item, the missing count, is not part of it)


def test_a_new_ic_not_checked_never_triggers_a_rerun(monkeypatch):
    import serve
    import bom_decoupling
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [{"key": "old", "refs": ["U1"]}])
    monkeypatch.setattr(serve.store, "bom", lambda p, write=False: [{"key": "old", "refs": ["U1"]}])
    monkeypatch.setattr(bom_decoupling, "review", lambda p, lines: {"rows": [{"ref": "U9", "status": "not_checked", "missing": []}] if any("U9" in (l.get("refs") or []) for l in lines) else []})
    res = {"actions": [{"type": "bom.propose", "line": "n", "changes": {"refs": ["U9"], "kind": "ic"}}]}
    out, still = serve._turn_contract("p", res, "x", False, False, None, lambda note: res)
    assert not still


def test_the_contract_runs_the_new_checks_and_still_reruns_once():
    res = {"actions": [{"type": "bom.propose", "line": "xt", "changes": {"refs": ["Y1"], "role": "crystal"}}]}
    n = []
    out, still, reran = te.run_contract(res, lambda r: te.contract_findings("x", False, False, r, lines=[]), lambda note: (n.append(1), res)[1])
    assert reran and still and len(n) == 1


def test_a_shell_script_that_wrote_is_not_rerun(monkeypatch):
    import serve
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [])
    first = {"reply": "I will.", "actions": [], "usage": {"calls": [{"tool": "Bash", "input": {"command": "python fix.py > out.txt"}}]}}
    assert serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: 1 / 0) == (first, [])


def test_a_read_only_shell_call_still_allows_the_rerun(monkeypatch):
    import serve
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [])
    first = {"reply": "I will.", "actions": [], "usage": {"calls": [{"tool": "Bash", "input": {"command": "ls"}}]}}
    second = {"reply": "Drawn.", "actions": [{"type": "netlist.write"}], "usage": {"calls": []}}
    res, _ = serve._turn_contract("p", first, BUTTON, True, False, None, lambda note: second)
    assert res is second


def test_the_waiting_label_is_neutral():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert '"Checking the answer"' in src and "and correcting it" not in src


# ---- a delete is a BOM change too (bom.delete, or bom.propose with changes.deleted / remove)
def _loads():
    return {"key": "cl", "refs": ["C1", "C2"], "role": "crystal load caps", "value": "18pF"}


def test_apply_cards_takes_deleted_lines_and_refs_off():
    import role_refs
    have = [_xtal(["Y1"]), _loads()]
    assert [l["key"] for l in role_refs.apply_cards(have, [{"type": "bom.delete", "line": "cl"}])] == ["xt"]
    got = role_refs.apply_cards(have, [{"type": "bom.delete", "line": "cl", "refs": ["C2"]}])
    assert next(l for l in got if l["key"] == "cl")["refs"] == ["C1"]
    got = role_refs.apply_cards(have, [{"type": "bom.propose", "line": "cl", "changes": {"remove": "C1"}}])
    assert next(l for l in got if l["key"] == "cl")["refs"] == ["C2"]
    assert [l["key"] for l in role_refs.apply_cards(have, [{"type": "bom.propose", "line": "cl", "changes": {"deleted": True}}])] == ["xt"]
    assert have[1]["refs"] == ["C1", "C2"]                       # the input is never changed


def test_a_delete_of_a_needed_load_cap_is_a_finding_alone():
    found = te.check_complete({"actions": [{"type": "bom.delete", "line": "cl", "refs": ["C2"], "reason": "unused"}]}, [_xtal(["Y1"]), _loads()])
    assert found and "crystal" in found[0] and "do not delete" in found[0]
    assert te.check_complete({"actions": [{"type": "bom.delete", "line": "other"}]}, [_xtal(["Y1"]), _loads(), {"key": "other", "refs": ["R9"]}]) == []


def test_a_delete_that_widens_an_old_gap_is_the_turns():
    have = [_xtal(["Y1"]), {**_loads(), "refs": ["C1"]}]                 # one load cap of two: an old gap
    assert te.check_complete({"actions": [{"type": "bom.delete", "line": "cl"}]}, have)
    assert te.check_complete({"actions": [_card("x", "decoupling", ["C9"])]}, have) == []       # a card that does not touch it: still not the turn's


def test_a_delete_of_a_decoupling_cap_the_datasheet_needs_is_a_finding():
    def decap(lines):
        caps = sum(len(l.get("refs") or []) for l in lines if l.get("role") == "decoupling")
        return [("U1", f"U1: {2 - caps} missing", 2 - caps)] if caps < 2 else []
    have = [{"key": "u1", "refs": ["U1"]}, {"key": "dc", "refs": ["C5", "C6"], "role": "decoupling"}]
    found = te.check_complete({"actions": [{"type": "bom.delete", "line": "dc", "refs": ["C6"]}]}, have, decap)
    assert found and "U1" in found[0]
    narrowed = [{"key": "u1", "refs": ["U1"]}, {"key": "dc", "refs": ["C5"], "role": "decoupling"}]     # U1 already short one: a delete widens it
    assert te.check_complete({"actions": [{"type": "bom.delete", "line": "dc"}]}, narrowed, decap)


def test_a_delete_the_student_asked_for_in_plain_words_is_not_fought():
    res = {"actions": [{"type": "bom.delete", "line": "cl"}]}
    have = [_xtal(["Y1"]), _loads()]
    assert te.contract_findings("Please delete C1 and C2, I use an oscillator", False, False, res, lines=have) == []
    assert te.contract_findings("\u05ea\u05de\u05d7\u05e7 \u05d0\u05ea \u05e7\u05d1\u05dc\u05d9 \u05d4\u05e2\u05d5\u05de\u05e1", False, False, res, lines=have) == []
    assert te.contract_findings("Clean up the BOM", False, False, res, lines=have)               # not asked: fought
    assert te.contract_findings("Delete C1 and C2", True, False, res, lines=have)                # a button's text is not the student's words
    assert te.contract_findings("don't delete anything, just fix it", False, False, res, lines=have)
    both = {"actions": [{"type": "bom.delete", "line": "cl"}, {"type": "bom.propose", "line": "x2", "changes": {"refs": ["Y2"], "role": "crystal"}}]}
    found = te.contract_findings("remove the load caps", False, False, both, lines=have)       # the asked delete is the baseline; a new crystal is still judged
    assert len(found) == 1 and "2 crystal" in found[0]


def test_asks_delete_reads_whole_words_only():
    for t in ("delete R5", "remove the LED", "I don't need the buzzer", "drop C3", "\u05d1\u05dc\u05d9 \u05d4\u05dc\u05d3", "\u05dc\u05d0 \u05e6\u05e8\u05d9\u05da \u05d0\u05ea \u05d6\u05d4"):
        assert te.asks_delete(t), t
    for t in ("add the cables", "\u05db\u05d1\u05dc\u05d9\u05dd", "\u05de\u05d7\u05e7\u05e8", "do not delete C5", "\u05d0\u05dc \u05ea\u05de\u05d7\u05e7 \u05d0\u05ea C5", "Check stock"):
        assert not te.asks_delete(t), t


def test_serve_contract_counts_a_delete_turn_and_reruns_once(monkeypatch):
    import serve
    have = [_xtal(["Y1"]), _loads()]
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: have)
    monkeypatch.setattr(serve.store, "bom", lambda p, write=False: have)
    import bom_decoupling
    monkeypatch.setattr(bom_decoupling, "review", lambda p, lines: {"rows": []})
    first = {"reply": "Removed the unused caps.", "actions": [{"type": "bom.delete", "line": "cl", "reason": "unused"}]}
    second = {"reply": "Kept them.", "actions": []}
    runs = []
    out, still = serve._turn_contract("p", first, "Clean up the BOM", False, False, None, lambda note: (runs.append(note), second)[1])
    assert out is second and not still and len(runs) == 1 and "crystal" in runs[0]
    runs.clear()
    out, still = serve._turn_contract("p", first, "Delete the load caps, I use an oscillator", False, False, None, lambda note: (runs.append(note), second)[1])
    assert out is first and not still and not runs                                           # asked in plain words: no re-run


def test_serve_contract_widened_decoupling_gap_via_its_decap(monkeypatch):
    import serve
    import bom_decoupling
    have = [{"key": "u1", "refs": ["U1"], "kind": "ic"}, {"key": "dc", "refs": ["C5", "C6"], "role": "decoupling"}]
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: have)
    monkeypatch.setattr(serve.store, "bom", lambda p, write=False: have)

    def review(p, lines):
        n = sum(len(l.get("refs") or []) for l in lines if l.get("key") == "dc")
        return {"rows": [{"ref": "U1", "status": "missing", "missing": ["100 nF high-frequency for VDD"] * (3 - n)}]}
    monkeypatch.setattr(bom_decoupling, "review", review)
    first = {"reply": "ok", "actions": [{"type": "bom.delete", "line": "dc", "refs": ["C6"]}]}
    out, still = serve._turn_contract("p", first, "tidy the BOM", False, False, None, lambda note: first)
    assert still and "U1" in still[0]


# ---- decided, not built (15/12): what the contract leaves to others, with the reason pinned
def test_strap_resistors_are_not_a_bom_gap_a_strap_tied_straight_to_a_rail_needs_none():
    """The boot table names a family's strap pins from its part number, but whether a strap needs a resistor is in the netlist: BOOT0 tied
    straight to ground, or driven by another part, is tied with no resistor. A BOM-time count would guess, so the contract does not judge it."""
    import boot_straps
    mcu = {"ref": "U1", "mpn": "STM32F411CEU6", "pins": [{"num": "44", "name": "BOOT0", "net": "GND"}, {"num": "20", "name": "PB2", "net": "GND"}]}
    assert boot_straps.family_of(mcu["mpn"]) and boot_straps.findings([mcu]) == []
    res = {"actions": [{"type": "bom.propose", "line": "u1", "changes": {"refs": ["U1"], "mpn": "STM32F411CEU6", "kind": "ic"}}]}
    assert te.check_complete(res, []) == []


def test_no_swap_check_a_build_not_known_verdict_is_not_a_failure(tmp_path, monkeypatch):
    """C13: the only offline verdict is "known to build" / "not known"; a part with package "SMD" and no downloaded data is "not known" yet
    builds from its live download (the C13 card itself). A re-run on that verdict would send back a good swap, so there is no swap check."""
    import partlib
    monkeypatch.setattr(partlib, "library_dir", lambda p: tmp_path)
    known, why = partlib.build_known("p", {"package": "SMD", "lcsc": "C111196"})
    assert known is False and "may still work" in why
    a = {"type": "bom.propose", "line": "j3", "changes": {"mpn": "A", "package": "SMD", "lcsc": "C111196"}}
    b = {"type": "bom.propose", "line": "j3", "changes": {"mpn": "B", "package": "0402"}}
    assert te.contract_findings("swap J3", False, False, {"actions": [a, b]}, lines=[{"key": "j3", "refs": ["J3"]}]) == []
    assert not hasattr(te, "check_swap")
