"""Live round 16/12, agent-side faults (REPORT.md top problems 4 and 8; confusions C12-C15, C19, C28, C30, C31)."""
import json

import serve

BUTTON = "Draw the schematic from the approved parts."


def _chat(text, generated=True):
    return [{"role": "agent", "text": "The parts are approved."}, {"role": "user", "text": text, **({"generated": True} if generated else {})}]


def _draw_why(text, a, generated=True):
    chat = _chat(text, generated)
    said = serve.consent_words(chat, text, "draw")
    page = bool(said) and said != serve.consent_words(chat, text)
    return serve._draw_consent(dict(a, student_said=said) if page and not a.get("replace") else a, said,
                               serve.earlier_student_messages(chat, "draw", text), serve.previous_agent_text(chat, text))


# ---------------------------------------------------------------- 1 (C31): the page's own Draw request button is the student's request
def test_the_pages_draw_button_is_the_students_request_whatever_the_agent_quotes():
    assert serve.consent_words(_chat(BUTTON), BUTTON, "draw") == BUTTON
    assert _draw_why(BUTTON, {"student_said": "Ask the agent to write the schematic"}) == ""
    assert _draw_why(BUTTON, {}) == ""


def test_the_button_grants_draw_only_and_never_a_replace():
    assert serve.consent_words(_chat(BUTTON), BUTTON, "place") == ""
    assert serve.consent_words(_chat(BUTTON), BUTTON) == ""
    assert _draw_why(BUTTON, {"student_said": BUTTON, "replace": True}) != ""


def test_any_other_button_text_is_still_no_consent():
    other = "Draw the schematic from the approved parts, and place them."
    assert serve.consent_words(_chat(other), other, "draw") == ""
    assert _draw_why(other, {"student_said": other}) != ""
    ask = "What is wrong in sheet 01? Draw the schematic from the approved parts."
    assert _draw_why(ask, {"student_said": ask}) != ""


def test_the_same_words_typed_by_the_student_are_judged_as_before():
    assert _draw_why(BUTTON, {"student_said": BUTTON}, generated=False) == ""


# ---------------------------------------------------------------- 2 (C14, C15): wrong quantities go back to the agent once; one button for the rest
import turn_effects as te  # noqa: E402


def _card(line, role, **ch):
    return {"type": "bom.propose", "line": line, "new": True, "changes": {"role": role, **ch}, "reason": "r"}


def test_a_designator_keyed_card_without_refs_is_judged_as_the_one_part_the_store_makes_of_it():
    found = te.check_counts({"actions": [_card("R1", "the two CC pull-down resistors"), _card("C3", "the 2 load caps of the crystal"),
                                         _card("U1", "the MCU")]})
    assert len(found) == 2 and "line R1" in found[0] and "line C3" in found[1]


def test_a_qty_or_refs_that_match_the_text_is_no_finding():
    assert te.check_counts({"actions": [_card("R1", "the two CC pull-down resistors", qty=2),
                                        _card("C3", "the 2 load caps of the crystal", refs=["C3", "C4"])]}) == []


def test_a_card_that_changes_only_the_mpn_of_a_line_takes_the_lines_role_and_refs():
    rows = [("R6", "the two I2C pull-ups", ["R6"])]
    assert len(te.check_counts({"actions": [{"type": "bom.propose", "line": "R6", "changes": {"mpn": "X"}}]}, rows)) == 1
    assert te.check_counts({"actions": [{"type": "bom.propose", "line": "R6", "changes": {"mpn": "X"}}]}, [("R6", "the two I2C pull-ups", ["R6", "R7"])]) == []


def test_the_store_and_the_turn_check_agree_on_a_designator_keyed_card(empty):
    import store
    rec = store.propose_bom(empty, "R1", {"role": "the two CC pull-down resistors", "value": "5.1k"}, "r", new=True)
    assert bool(rec.get("count_warning")) == bool(te.check_counts({"actions": [_card("R1", "the two CC pull-down resistors")]}))


def test_two_or_more_cards_in_doubt_get_one_button_and_approve_all_counts_them():
    from test_e2e1211_s_qty import _render
    out = _render("""
const mkc = (id, line, w) => ({id, kind: 'bom', status: 'pending', line, new: true, changes: {refs: [line], value: '5.1k', role: 'x'}, reason: 'r', count_warning: w});
S = {proposals: [], bom: []}; S.proposals = [mkc('p1', 'R1', 'says 2'), mkc('p2', 'R6', 'says 2'), mkc('p3', 'C9', '')];
const b = propListHTML(S.proposals), one = propListHTML([S.proposals[0], S.proposals[2]]);
console.log(JSON.stringify([(b.match(/data-act="prop-fix-qty"/g) || []).length, (b.match(/prop-fix-qty-all/g) || []).length, b.includes('data-lines="R1,R6"'),
  b.includes('fix the quantities (2)'), (one.match(/data-act="prop-fix-qty"/g) || []).length, propActsHTML(['p1', 'p2', 'p3'], true).includes('Approve all (2 quantities in doubt)'),
  propActsHTML(['p3'], true).includes('Approve all<')]));
""")
    assert out == "[0,1,true,true,1,true,true]"


# ---------------------------------------------------------------- 5 (C13): many BOM cards are one phrase with the count
def test_many_bom_cards_are_one_phrase_with_the_count():
    applied = [f"bom.propose: {r}" for r in ("U1", "J1", "R1 (warning: R1: the role names 2 parts)", "C3")] + ["idea.propose: x", "idea.propose: y"]
    line = te.text(applied, [])
    assert line == "Changed in this turn: proposed 4 BOM changes; added a requirement (x2)."
    assert te.text(applied, [], lang="he").startswith("השתנה בתור הזה: הוצעו 4 שינויים ב-BOM;")
    assert te.text(["bom.propose: U1"], []) == "Changed in this turn: proposed a BOM change (U1)."


# ---------------------------------------------------------------- 3 (C28, C30): claims against the tables; no stale warning
import model  # noqa: E402
import store  # noqa: E402


def _line(project, key, refs, **f):
    store.propose_bom(project, key, {"refs": refs, "value": "100nF", **f}, "r", new=True)
    p = [x for x in store.proposals(project) if x.get("status") == "pending"][-1]
    store.decide(project, p["id"], "approved")


def test_a_part_number_or_refs_the_reply_says_were_set_and_the_bom_does_not_hold_are_named(empty):
    _line(empty, "C1", ["C1"], lcsc="C15850")
    _line(empty, "C2", ["C2"])
    _line(empty, "C15", ["C15"])
    reply = "Done. C1/C2 = C15850, both in stock.\nThe card now carries C15-C17 for the supply pins.\nC2 could also use C1525 or C307331 if you prefer."
    assert serve.claims_not_held(empty, reply) == ["C2 = C15850", "C16", "C17"]
    assert serve.claims_not_held(empty, "C1 = C15850.") == [] and serve.claims_not_held(empty, "C9 = C15850 would be a choice") == []
    for said in ("C2 does not have C15850 yet.", "C2 has no code; C15850 is out of stock", "Should C2 be set to C15850?", "I suggest C2 = C15850."):
        assert serve.claims_not_held(empty, said) == [], said


def test_the_warning_goes_once_the_bom_holds_what_it_names(empty):
    _line(empty, "C2", ["C2"])
    _line(empty, "C15", ["C15"])
    named = "bom.check: WARNING: C16, C17 named in the reply but in no BOM line (add it to the line's refs)"
    claim = "bom.check: WARNING: " + serve.CLAIM_WARNING + "C2 = C15850, C16"
    chat = [{"role": "agent", "text": "x", "applied": ["bom.propose: C15", named, claim], "warned": serve.warned_map([named, claim])}]
    model.drop_stale_ref_warnings(empty, chat)
    assert chat[0]["applied"][1].startswith("bom.check: WARNING: C16, C17 named")
    store.propose_bom(empty, "C15", {"refs": ["C15", "C16", "C17"]}, "r")            # a card waits that holds them
    store.propose_bom(empty, "C2", {"lcsc": "C15850"}, "r")
    chat = [{"role": "agent", "text": "x", "applied": ["bom.propose: C15", named, claim], "warned": serve.warned_map([named, claim])}]
    model.drop_stale_ref_warnings(empty, chat)
    assert chat[0]["applied"] == ["bom.propose: C15"] and chat[0]["warned"] == {}


def test_a_part_still_missing_stays_named_alone(empty):
    _line(empty, "C15", ["C15", "C16"])
    named = "bom.check: WARNING: C16, C17 named in the reply but in no BOM line (add it to the line's refs)"
    chat = [{"role": "agent", "applied": [named], "warned": serve.warned_map([named])}]
    model.drop_stale_ref_warnings(empty, chat)
    assert chat[0]["applied"] == ["bom.check: WARNING: C17 named in the reply but in no BOM line (add it to the line's refs)"]
    assert list(chat[0]["warned"].values()) == ["C17 named in the reply but in no BOM line (add it to the line's refs)"]


def test_the_warning_line_has_one_click_to_ask_again():
    from test_e2e1211_s_qty import _render
    out = _render("""
const a = chatAskAgainBtn('bom.check: WARNING: x', 'the reply says these are set, but no BOM line or waiting card holds them: C2 = C15850');
console.log(JSON.stringify([a.includes('data-act="ask-agent"'), a.includes('the BOM does not hold them: C2 = C15850.'), chatAskAgainBtn('bom.propose: R1', 'w')]));
""")
    assert out == '[true,true,""]'


# ---------------------------------------------------------------- 4 (C19): one button for every line with no part number
def test_lines_without_a_part_number_get_one_button_and_one_request():
    from ui_whole import ui_source
    import shutil
    import subprocess
    import tempfile
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = ui_source("js/kit.js", "js/core.js", "js/chat.js", "js/views/bom.js") + """
S = {bom: [{key: 'U1', refs: ['U1'], mpn: 'STM32G0', qty: 1}, {key: 'R1', refs: ['R1', 'R2'], value: '5.1k', package: '0402', qty: 2},
           {key: 'J1', refs: ['J1'], mpn: '-', description: 'USB-C', qty: 1}, {key: 'C9', refs: ['C9'], value: '1uF', qty: 1, dnp: true}]};
const sent = []; send = (t, o) => sent.push([t, o]); showChat = () => {}; setView = () => {};
console.log(JSON.stringify(bomNoPnLines().map(l => l.key)));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(src)
    r = subprocess.run([node, fh.name], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout.strip().splitlines()[-1])
    assert "R1" in got and "J1" in got and "U1" not in got
    bom = open("ui/js/views/bom.js", encoding="utf-8").read()
    head = bom[bom.index("function bomHeader("):bom.index("function bomLibNote(")]
    assert "Find the missing part numbers (${missing.length})" in head and "missing.length > 1" in head
    h = bom[bom.index("onAct('bom-find-mpn-all'"):bom.index("onAct('bom-find-lcsc'")]
    assert "One BOM proposal card per line".lower() in h.lower() and "send(text, {ctx: null, generated: true})" in h
