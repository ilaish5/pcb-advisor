"""UX 20/12 (b): no false "Stopped" line under an honest reply, and a step answer never split in the middle of a sentence."""
import json
import pathlib
import re
import subprocess

import pytest

import turn_truth as tt
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parents[1]
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


# 1. "Stopped" only for a real Stop
HONEST = ["I cannot draw the schematic from here, so nothing was started. Press Draw on the Schematic page and I will draw it then.",
          "I haven't started anything. I'll draw it once the library is built.",
          "Nothing has been drawn yet; I will draw it in my next reply.",
          "I was not able to place the parts: the schematic is a draft. I'll place them after the redraw.",
          "\u05dc\u05d0 \u05d4\u05ea\u05d7\u05dc\u05ea\u05d9 \u05db\u05dc\u05d5\u05dd. \u05d0\u05e6\u05d9\u05d9\u05e8 \u05e2\u05db\u05e9\u05d9\u05d5 \u05d0\u05ea \u05d4\u05e1\u05db\u05de\u05d4."]


@pytest.mark.parametrize("reply", HONEST)
def test_a_reply_that_says_nothing_was_done_gets_no_line(reply):
    assert tt.says_nothing_ran(reply)
    for refused in ([], ["altium.draw_schematic: not run. no consent"]):      # a refusal is told in its own "(Not applied: ...)" paragraph
        assert tt.closing_lines(reply, [], [], refused, first_reply=True) == []
        assert tt.closing_lines(reply, [], [], refused) == []


@pytest.mark.parametrize("reply", ["I'm not drawing anything now.", "I am not placing the parts now: the board outline is missing."])
def test_a_negated_now_is_no_promise_and_no_claim(reply):
    assert not tt.promises_work(reply, [], [])
    assert tt.closing_lines(reply, [], [], [], first_reply=True) == []


def test_an_unkept_promise_is_still_corrected_in_neutral_words():
    for reply in ("I will draw it in my next reply.", "I'm drawing the schematic now."):
        line = tt.closing_lines(reply, [], [], [], first_reply=True)
        assert line and "nothing ran" in line[0] and "Stopped" not in line[0] and line[0].startswith("(Note:")
    he = tt.stopped_line([], [], "\u05d0\u05e6\u05d9\u05d9\u05e8 \u05e2\u05db\u05e9\u05d9\u05d5", "he")
    assert "\u05e0\u05e2\u05e6\u05e8" not in he                                        # no "stopped" in Hebrew either


def test_a_claimed_altium_action_that_did_not_run_is_still_corrected():
    line = tt.closing_lines("I placed the parts on the board.", [], [], [], first_reply=True)
    assert line == ["No action ran in this reply"]          # the existing fact line, unchanged


def test_work_that_ran_still_gets_done_and_not_done_even_when_the_reply_hedges():
    line = tt.closing_lines("Nothing was routed yet; I will route it in my next reply.", ["altium.place_pcb: 12 parts"], [], [])
    assert line and line[0].startswith("(Done: parts placed")


def test_no_stopped_words_left_in_the_server_lines():
    assert not any("Stopped" in v.get("en", "") for v in tt.MSG.values())


# 2. the step answer splits at a sentence end only
def _fn(name):
    i = PREV.index("function " + name)
    return PREV[i:PREV.index("\n}\n", i) + 3]


def _compact(texts, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    sent = re.search(r"const PV_SENT_END = .*;", PREV).group(0)
    script = ("const PV_TAIL_RE=/$^/, PV_DRC_RE=/$^/;\n" + sent + "\n" + _fn("pvSegments") + _fn("pvCompact") + _fn("pvSentenceBreak")
              + f"console.log(JSON.stringify({json.dumps(texts)}.map(t => pvCompact(t, []))));")
    f = tmp_path / "t.js"
    f.write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


DRAFT = ("The schematic is still a draft: U1, U2 are placeholders, not the library symbol. Build the library and draw the schematic again "
         "(Schematic page), then place the parts: a part placed now is linked to the placeholder's schematic id, the redraw makes a new "
         "component with a new id, and Update PCB would then add the part again. Nothing was changed.")


def test_a_long_refusal_breaks_at_a_sentence_end_never_inside_one(tmp_path):
    c = _compact([DRAFT], tmp_path)[0]
    assert c["head"] == "The schematic is still a draft: U1, U2 are placeholders, not the library symbol."
    assert c["rest"].startswith("Build the library") and "..." not in c["head"]
    assert (c["head"] + " " + c["rest"]) == DRAFT                       # nothing dropped


def test_no_sentence_end_before_the_limit_shows_the_whole_text(tmp_path):
    one = "A single long sentence with no end before the limit " + "and more words " * 20 + "that ends here."
    assert _compact([one], tmp_path)[0] == {"head": one, "rest": "", "warnings": []}


def test_abbreviations_and_decimals_are_no_sentence_ends(tmp_path):
    t = ("Keep the 3.3 V rail short, e.g. under the chip, and R4.1 near pin 2 " + "so the loop stays small " * 7 + "always. Then route the rest.")
    c = _compact([t], tmp_path)[0]
    assert c["rest"] in ("", "Then route the rest.") and "e.g." in c["head"] and "3.3 V" in c["head"]


def test_a_semicolon_in_prose_is_no_break_but_a_step_summary_keeps_its_clauses(tmp_path):
    prose = "Place refused: the outline is missing; draw it on the PCB page first. Nothing was changed."
    summary = "Altium: 12 parts placed; board 50 x 40 mm; own check: 0 overlaps"
    a, b = _compact([prose, summary], tmp_path)
    assert a == {"head": prose, "rest": "", "warnings": []}
    assert b["head"] == "Altium: 12 parts placed; own check: 0 overlaps" and b["rest"] == "board 50 x 40 mm"


def test_the_fix_is_in_the_shared_helper_every_step_uses():
    assert PREV.count("pvCompact(") >= 3 and "pvSentenceBreak(t, max)" in _fn("pvCompact")
    assert "lastIndexOf(' ', max)" not in _fn("pvCompact")
