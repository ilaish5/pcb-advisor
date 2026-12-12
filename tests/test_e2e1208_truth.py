"""E2E 2026-12-08, lane A (truth): T01 T02 T03 T04 T05 T07 T11 T12."""
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import serve          # noqa: E402
import store          # noqa: E402
import turn_truth     # noqa: E402

AGENTS = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
KIT = (REPO / "ui" / "js" / "kit.js").read_text(encoding="utf-8")


# ---- T07: "yes, replace" is a yes; negations are not -------------------------------------------------------------
REPLACE_Q = "The sheet already has parts. Should I replace it and redraw the schematic?"


@pytest.mark.parametrize("said", ["yes, replace", "Yes, replace.", "yes replace", "yes, replace it", "yes, redraw", "כן, תחליף"])
def test_t07_yes_plus_verb_grants_replace(said):
    q = REPLACE_Q if said.isascii() else "להחליף את הסכמה הקיימת?"
    assert serve._consent("draw", {"student_said": said, "replace": True}, said, [], q) == ""


@pytest.mark.parametrize("said", ["no", "no, don't replace", "yes, but don't replace", "yes, replace it but wait", "don't", "not yet", "yes, I'll replace it myself", "לא"])
def test_t07_no_and_negations_do_not_grant(said):
    q = REPLACE_Q if said.isascii() else "להחליף את הסכמה הקיימת?"
    assert serve._consent("draw", {"student_said": said, "replace": True}, said, [], q) != ""


LONG = ("yes, replace. About C2: the 16 V is on the part card that opens when I click C2 in the Schematic drawing; it shows MPN TAJA226K016RNJ, 16 V. "
        "Please make that card agree with 10 V (TAJA226K010RNJ) like the BOM and the label. BOOT0: F-012 is already settled (ERC net BOOT0 = R5-1, SW2-3/4, U1-44).")


EARLIER = ("Two changes before Layout: (1) PB2 (BOOT1) must not go straight to GND: put a 10k resistor (use the existing 0402 10k BOM line) between PB2 and GND, "
           "redraw the schematic and re-run the check. (2) C2 = LCSC C11366: the drawing label says 22uF tantalum 10V, the part card says TAJA226K016RNJ 16 V. "
           "Which rating is it really? Make the label, the BOM and the card agree.")


@pytest.mark.parametrize("said", ["(1) Where is F-011? I don't see it on this page.", "I do not know which pin that is.", "I don't have the datasheet yet, which pin?",
                                  "I don't understand the warning."])
def test_t07_dont_see_know_have_is_no_stop(said):
    assert not serve._STOP_ANY.search(said, "draw")


@pytest.mark.parametrize("said", ["don't draw it", "do not replace it", "don't", "wait", "stop", "not yet", "no", "אל תשרטט",
                                  "I don't think you should draw it", "I don't feel you should draw the schematic"])
def test_t07_real_stops_still_stop(said):
    assert serve._STOP_ANY.search(said, "draw")


def test_t07_earlier_question_with_dont_see_does_not_cancel_a_later_yes():
    earlier = [EARLIER, "Three short things: (1) Where is F-011? I don't see it on this page. (2) Give me the datasheet link. (3) Does anything still block the stage?"]
    a = {"student_said": EARLIER, "replace": False}
    why = serve._consent_base("draw", a, "ok", earlier, "")
    assert "no, wait or stop" not in why, why


def test_t07_yes_replace_followed_by_other_requests_is_not_read_as_no():
    why = serve._consent_base("draw", {"student_said": "yes, replace", "replace": True}, LONG, [], REPLACE_Q)
    assert "no, wait or stop" not in why, why
    assert not serve._STOP_ANY.search(LONG, "draw")


# ---- T01: a diagram edit finds frames; the refusal is a plain sentence and the claim is corrected --------------------
def _diagram(empty):
    store.apply_diagram_edit(empty, [
        {"op": "add_shape", "id": "s_a", "type": "block", "x": 100, "y": 100, "w": 120, "h": 60, "text": "A"},
        {"op": "add_frame", "id": "f_board", "title": "Board", "x": 40, "y": 40, "w": 400, "h": 300},
    ])


def test_t01_update_shape_on_a_frame_id_updates_the_frame(empty):
    _diagram(empty)
    store.apply_diagram_edit(empty, [{"op": "update_shape", "id": "f_board", "text": "Main board", "x": 50}])
    fr = {f["id"]: f for f in store.load_idea_working(empty)["diagram"]["frames"]}["f_board"]
    assert fr["title"] == "Main board" and fr["x"] == 50


def test_t01_delete_shape_on_a_frame_id_deletes_the_frame(empty):
    _diagram(empty)
    store.apply_diagram_edit(empty, [{"op": "delete_shape", "id": "f_board"}])
    assert not store.load_idea_working(empty)["diagram"]["frames"]


def test_t01_one_bad_op_changes_nothing(empty):
    _diagram(empty)
    with pytest.raises(ValueError):
        store.apply_diagram_edit(empty, [{"op": "update_shape", "id": "s_a", "text": "B"}, {"op": "update_shape", "id": "nope", "text": "x"}])
    assert store.load_idea_working(empty)["diagram"]["shapes"][0]["text"] == "A"


def test_t01_the_raw_refusal_never_reaches_the_student():
    refused = ["idea.diagram.edit: shape f_board not found"]
    txt = turn_truth.not_applied_text("en", refused)
    assert "idea.diagram.edit" not in txt and "f_board" not in txt and "diagram was not changed" in txt
    assert "idea.diagram.edit" not in turn_truth.stopped_line(refused, [], "I'm editing the diagram now.", "en")


def test_t01_a_claim_that_the_diagram_is_updated_is_corrected():
    refused = ["idea.diagram.edit: shape f_board not found"]
    lines = turn_truth.closing_lines("I updated the diagram with the new frame.", [], [], refused)
    assert any("diagram was not changed" in x for x in lines), lines
    assert not turn_truth.closing_lines("I updated the diagram.", ["idea.diagram.edit"], [], [])
    assert not turn_truth.diagram_claim_correction("I could not change the diagram.", [], refused)


# ---- T02: confirmed rows lose "(assumed)" wherever it stands ---------------------------------------------------------
@pytest.mark.parametrize("text, want", [("Supply 3.3 V (assumed) from USB", "Supply 3.3 V from USB"), ("Supply 3.3 V (assumed)", "Supply 3.3 V"),
                                        ("(assumed) 3.3 V rail", "3.3 V rail")])
def test_t02_clear_assumed_strips_the_mark_anywhere(text, want):
    it = store.clear_assumed({"text": text, "assumed": True})
    assert it["assumed"] is False and it["text"] == want


# ---- T03: the agent's description is proposed until the student accepts -----------------------------------------------
def test_t03_agents_description_is_proposed_not_accepted(empty):
    store.set_idea_goal(empty, "Mine.", by="student")
    idea = store.set_idea_goal(empty, "Agent text.", by="agent")
    assert idea["goal_status"] == "proposed" and idea["goal_prev"]["text"] == "Mine."
    idea = store.set_idea_goal(empty, "Agent text 2.", by="agent")           # a second try keeps the ORIGINAL text to put back
    assert idea["goal_prev"]["text"] == "Mine."
    idea = store.decide_idea_goal(empty, accept=True)
    assert idea["goal"] == "Agent text 2." and idea["goal_status"] == "confirmed"


def test_t03_dismiss_puts_the_old_text_back(empty):
    store.set_idea_goal(empty, "Mine.", by="student")
    store.set_idea_goal(empty, "Agent text.", by="agent")
    idea = store.decide_idea_goal(empty, accept=False)
    assert idea["goal"] == "Mine." and idea["goal_by"] == "student"


# ---- T04 / T05: what the tag means; the sourced limits --------------------------------------------------------------
def test_t04_agent_is_told_what_no_source_means():
    assert re.search(r'"Value not backed by a datasheet" tag[^.]*means only this', AGENTS) and "cites no Idea requirement" in AGENTS


def test_t04_tag_counts_an_idea_citation_as_a_source():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    start = KIT.index("const SPEC_CLAIM")
    end = KIT.index("const NO_SOURCE_TIP")
    code = KIT[start:end] + """
const cases = [
 [{sources: [], reason: 'Needs 3.3 V per the Idea requirement "Power".'}, false],
 [{sources: [], reason: 'Idea requirement: 500 mA from USB.'}, false],
 [{sources: ['Idea: Power'], reason: '3.3 V rail'}, false],
 [{sources: [], reason: 'Rated 3.3 V, 10 uF.'}, true],
 [{sources: ['ds.pdf p.2'], reason: '3.3 V'}, false],
 [{sources: [], reason: 'fits the footprint'}, false]];
for (const [p, want] of cases) if (propNoSource(p) !== want) { console.log('FAIL', JSON.stringify(p)); process.exit(1); }
"""
    r = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_t05_agent_is_told_where_the_jlc_limits_are_sourced():
    low = AGENTS.lower()
    assert "scripts/jlc_preset.py" in AGENTS and "pcb-capabilities.en.md" in AGENTS and "never say such a limit" in low


# ---- T11: BOM decoupling against the datasheet --------------------------------------------------------------------------
import bom_decoupling  # noqa: E402

DS = "Power supply scheme\nVDD  100 nF + 4.7 uF\n"


def _bom(*caps):
    lines = [{"refs": ["U1"], "mpn": "FOO123", "value": "FOO123", "kind": "ic"}]
    lines += [{"refs": [f"C{i + 1}"], "value": v} for i, v in enumerate(caps)]
    return lines


def test_t11_no_datasheet_is_not_checked_never_ok():
    r = bom_decoupling.review("x", lines=_bom("100nF"), datasheets={})
    assert r["rows"][0]["status"] == "not_checked" and "not checked" in r["text"].lower() and "nothing wrong" not in r["text"].lower()


def test_t11_missing_datasheet_value_is_a_finding():
    r = bom_decoupling.review("x", lines=_bom("100nF"), datasheets={"U1": DS})
    row = r["rows"][0]
    assert row["status"] == "missing", row
    assert any("4.7 uF" in m for m in row["missing"]) and r["findings"]


def test_t11_covered_when_the_bom_has_the_values():
    r = bom_decoupling.review("x", lines=_bom("100nF", "4.7uF"), datasheets={"U1": DS})
    assert r["rows"][0]["status"] == "covered" and not r["findings"]


def test_t11_review_request_is_recognised():
    assert bom_decoupling.is_review_request("review the BOM") and not bom_decoupling.is_review_request("what is a BOM?")


# ---- T12: an unfinished check is written to the ledger ------------------------------------------------------------------
import ledger  # noqa: E402


def test_t12_unfinished_check_becomes_an_open_item(empty):
    reply = "The crystal looks fine. I have not checked the Y1 drive level yet. Next I will route the board."
    assert ledger.unfinished_checks(reply) == ["I have not checked the Y1 drive level yet."]
    _new, ids = ledger.annotate_reply(empty, reply, [])
    assert ids, "the unfinished check must be on the list"
    items = ledger.load(empty)["items"]
    assert any(it.get("unfinished") and it["state"] == "open" and "Y1 drive level" in it["title"] for it in items)
    ledger.annotate_reply(empty, reply, [])
    assert len([it for it in ledger.load(empty)["items"] if it.get("unfinished")]) == 1


@pytest.mark.parametrize("reply", ["I checked the Y1 drive level: 0.2 mW.", "Do you want me to check the drive level?", "The BOM is done."])
def test_t12_finished_checks_make_no_item(reply):
    assert ledger.unfinished_checks(reply) == []


# ---- review fixes ---------------------------------------------------------------------------------------------------
def test_r2_t12_unfinished_item_note_is_not_the_limit_note(empty):
    new, ids = ledger.annotate_reply(empty, "I have not checked the Y1 drive level yet.", [])
    assert ids and "does not do" not in new and "Not done yet" in new and "Findings list" in new


def test_r3_t11_partial_flag_makes_it_not_checked(monkeypatch):
    import decap_requirements
    monkeypatch.setattr(decap_requirements, "requirement", lambda n, m="", t="": (
        {"group": "g", "partial": True, "schemes": [{"per_pin": [{"role": "hf", "farads": 1e-7}], "per_device": [], "why": "w"}]} if n == "VDD" else None))
    r = bom_decoupling.review("x", lines=_bom("100nF"), datasheets={"U1": "x"})
    row = r["rows"][0]
    assert row["status"] == "not_checked" and "only one value" in row["why"] and r["not_checked"] and not r["findings"]
    assert "present on the BOM" not in r["text"]


def test_r4_t11_missing_line_has_no_none(monkeypatch):
    import decap_requirements
    monkeypatch.setattr(decap_requirements, "requirement", lambda n, m="", t="": (
        {"group": "g", "schemes": [{"per_pin": [{"farads": 4.7e-6}], "per_device": [], "why": "w"}]} if n == "VDD" else None))
    r = bom_decoupling.review("x", lines=_bom("100nF"), datasheets={"U1": "x"})
    assert "None" not in r["text"] and r["rows"][0]["status"] == "missing"


def test_r5_t04_ordinary_word_idea_is_not_a_citation():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    start, end = KIT.index("const SPEC_CLAIM"), KIT.index("const NO_SOURCE_TIP")
    code = KIT[start:end] + """
for (const r of ['Better idea: 10 uF at 3.3 V', 'good idea, 3.3 V rail', 'my idea requirement is 3.3 V'])
  if (!propNoSource({sources: [], reason: r})) { console.log('FAIL', r); process.exit(1); }
if (propNoSource({sources: [], reason: 'Per the Idea requirement "Power": 3.3 V'})) { console.log('FAIL idea'); process.exit(1); }
"""
    r = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_r6_t05_example_limits_carry_their_qualifiers():
    assert "1 oz" in AGENTS and "0.13 mm" in AGENTS
    assert re.search(r"0\.09 mm multilayer", AGENTS) and re.search(r"0\.10 mm on 1-2 layers", AGENTS)


@pytest.mark.parametrize("text", ["What is wrong in the BOM?", "Is the BOM ok?", "can you check the BOM", "review the BOM", "Are there missing parts in my BOM?",
                                  "any problems with the bom"])
def test_r7_t11_bom_questions_start_the_check(text):
    assert bom_decoupling.is_review_request(text)


@pytest.mark.parametrize("text", ["what is a BOM?", "add a 10k resistor", "export the BOM as CSV"])
def test_r7_t11_other_messages_do_not(text):
    assert not bom_decoupling.is_review_request(text)


def test_r7_t11_wiring_in_serve_runs_the_check():
    src = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "bom_decoupling.is_review_request(text)" in src and "bom_decoupling.review(proj)" in src


def test_r8_t01_refusal_sentence_follows_the_cause():
    nf = turn_truth.plain_refusal("idea.diagram.edit: shape f_board not found")
    bad = turn_truth.plain_refusal("idea.diagram.edit: invalid fill")
    assert "not on the diagram" in nf
    assert "not on the diagram" not in bad and "not valid" in bad and "none of that batch" in bad
    assert "idea.diagram.edit" not in bad and "fill" not in bad
    assert "not valid" in turn_truth.plain_refusal("idea.diagram.edit: too many ops (max 100)", "en")
    assert "frame f1 not found" not in turn_truth.plain_refusal("idea.diagram.edit: frame f1 not found")
