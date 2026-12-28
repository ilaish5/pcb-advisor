"""A12: in a Hebrew conversation the end line of a turn and the chips are in Hebrew, for every action kind, not only six."""
import re
from pathlib import Path

import pytest

import turn_effects

CHAT_JS = (Path(__file__).resolve().parent.parent / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
_LATIN_OK = re.compile(r"Altium|BOM|OutJob|DFM|JLC|PcbDoc")


def test_every_done_and_not_run_phrase_has_a_hebrew_one():
    assert set(turn_effects._WORDS) <= set(turn_effects._WORDS_HE)
    assert set(turn_effects._NOT_RUN) <= set(turn_effects._NOT_RUN_HE)


def test_the_hebrew_end_line_has_no_english_words():
    applied = ["idea.propose: x", "idea.propose: y", "idea.describe", "idea.diagram.edit", "altium.run_drc", "outjob.generate"]
    refused = ["netlist.write: not run. J1: pin name EH is not a pin"]
    line = turn_effects.text(applied, refused, lang="he")
    assert "השתנה בתור הזה" in line and "(x2)" in line
    stripped = re.sub(r"J1: pin name EH is not a pin", "", _LATIN_OK.sub("", line))     # the reason of a refusal is the tool's own text
    assert not re.search(r"[A-Za-z]{3,}", stripped.replace("x2", "")), line


def test_the_chip_sends_the_label_it_shows():
    """A chip's text becomes the student's message: the server reads the reply language from it, so a Hebrew chip must send Hebrew."""
    assert "function chatChipLabel(" in CHAT_JS and "CHAT_CHIP_HE" in CHAT_JS
    assert 'data-text="${esc(chatChipLabel(s.text))}">${esc(chatChipLabel(s.text))}</button>' in CHAT_JS
    assert 'data-text="${esc(s.text)}"' not in CHAT_JS.split("function chatSugs()")[1].split("function chatResetAt")[0]
    prompts = CHAT_JS.split("const CHAT_PROMPTS")[1].split("const CHAT_STAGE_NAMES")[0]
    table = CHAT_JS.split("const CHAT_CHIP_HE")[1].split("function chatChipLabel")[0]
    for q in re.findall(r"'((?:What|Which|Check|Review|Is|Why|Find|Do)[^']*)'", prompts):
        assert f"'{q}':" in table, q


def _is_he():
    """chatIsHe, the one place that decides a result line's language (Settings > Language first, else the text it sits under)."""
    return "function chatIsHe" + CHAT_JS.split("function chatIsHe", 1)[1].split("const CHAT_DONE_HE", 1)[0]


def _conv_he():
    return "function chatConvIsHe" + CHAT_JS.split("function chatConvIsHe", 1)[1].split("function msgHTML", 1)[0]


def _run(js):
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        with sync_api.sync_playwright() as p:
            b = p.chromium.launch()
            try:
                return b.new_page().evaluate(js)
            finally:
                b.close()
    except Exception as e:      # no browser installed here
        if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
            pytest.skip("no chromium")
        raise


def test_a_hebrew_chip_label_and_next_step_are_hebrew_only_in_a_hebrew_chat():
    full = "const CHAT_CHIP_HE" + CHAT_JS.split("const CHAT_CHIP_HE", 1)[1].split("const chatSuggestions", 1)[0]
    js = ("() => { let CONFIG = null, S = {chat: [{role: 'user', text: 'שלום'}]};" + _is_he() + _conv_he() + full + "const a = [chatChipLabel('What is still open?'), chatChipLabel('Help me with the next step: Review the BOM'),"
          " chatChipLabel('What is wrong in the BOM, and how do I fix it?')]; S = {chat: [{role: 'user', text: 'hello'}]}; a.push(chatChipLabel('What is still open?')); return a; }")
    he1, he2, he3, en = _run(js)
    assert not re.search(r"[A-Za-z]{4,}", he1) and he1 != "What is still open?"
    assert "Review the BOM" not in he2 and "Review" not in he2
    assert "BOM" in he3 and "What" not in he3
    assert en == "What is still open?"


def test_a_hebrew_red_box_names_the_action_not_its_id_and_isolates_the_reason():
    src = CHAT_JS.split("const CHAT_NOT_RUN_HE", 1)[1].split("/* An applied result with a warning", 1)[0]
    rec = "netlist.write:Main refused: J1: pin name EH is not a pin of library symbol KH-TYPE-C-16P"
    js = ("() => { let CONFIG = null; " + _is_he() + "const esc = t => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;'); const CHAT_NOT_RUN_HE" + src +
          f"return [chatRefusedHTML({rec!r}, 'שלום'), chatRefusedHTML({rec!r}, 'hello')]; }}")
    he, en = _run(js)
    assert "netlist.write" not in he and "כתיבת רשימת החיבורים" in he and "Main" in he
    assert '<bdi dir="ltr">J1: pin name EH is not a pin of library symbol KH-TYPE-C-16P</bdi>' in he
    assert "refused:" not in he
    # 13/12 (6cacc13d, 43652b09): no raw tool id in the chat in either language: English names the step in words too
    assert "netlist.write" not in en and "Writing the netlist (sheet Main) did not run: " in en
    assert "J1: pin name EH is not a pin of library symbol KH-TYPE-C-16P" in en and "refused:" not in en


def test_the_hebrew_end_line_isolates_english_inside_the_hebrew_line():
    line = turn_effects.text(["netlist.write:Main, notes"], ["netlist.write: not run. J1: pin name EH is not a pin"], lang="he")
    assert "\u2068Main\u2069" in line and "\u2068J1: pin name EH is not a pin\u2069" in line
    assert "\u2068" not in turn_effects.text(["netlist.write:Main"], [], lang="en")


def test_every_next_step_label_the_server_can_produce_has_a_hebrew_form():
    """The chip "Help me with the next step: <label>" takes the label from stages.py; a new label there must get a Hebrew form."""
    src = (Path(__file__).resolve().parent.parent / "scripts" / "stages.py").read_text(encoding="utf-8")
    labels = set(re.findall(r'"label": "([^"]+)"', src)) - {"Readiness could not be worked out"}        # that one is a readiness item
    labels |= {m.replace("Next: ", "") for m in re.findall(r'_go\("\w+", "([^"]+)"\)', src)}
    labels |= set(re.findall(r'"(\w+)"', src.split("LABELS = {")[1].split("}")[0])[1::2])             # the page names _go() falls back to
    labels |= set(re.findall(r'"([A-Z][A-Za-z ]+)"', next(l for l in src.splitlines() if l.strip().startswith("label = ("))))
    table = CHAT_JS.split("const CHAT_NEXT_HE = {")[1].split("};")[0]
    missing = sorted(x for x in labels if f"'{x}':" not in table)
    assert len(labels) >= 20 and not missing, missing



def test_the_hebrew_end_line_splits_the_sheet_out_of_a_refusal_like_the_red_box():
    line = turn_effects.text([], ["netlist.write: not run. Main refused: J1: pin name EH is not a pin"], lang="he")
    assert "refused" not in line and "(דף \u2068Main\u2069)" in line and "\u2068J1: pin name EH is not a pin\u2069" in line
    assert "Main refused: J1" in turn_effects.text([], ["netlist.write: not run. Main refused: J1: x"], lang="en")


def test_no_raw_invisible_bidi_characters_in_the_sources():
    for src in (CHAT_JS, (Path(__file__).resolve().parent.parent / "scripts" / "turn_effects.py").read_text(encoding="utf-8")):
        assert "\u2068" not in src and "\u2069" not in src


def _fn(name, upto):
    return "function " + name + CHAT_JS.split("function " + name, 1)[1].split(upto, 1)[0]


def test_hebrew_chips_warning_header_and_retry_follow_the_chat_language():
    src = (_is_he() + _fn("chatActGroupChip", "onAct('chat-act-notes'") + _fn("chatIdeaLink", "function chatActChip") + _fn("chatActChip", "function chatActGroupChip") +
           "const CHAT_DONE_HE" + CHAT_JS.split("const CHAT_DONE_HE", 1)[1].split("/* A notice about files", 1)[0] + _fn("chatWarnHTML", "/* which engine"))
    js = ("() => { let CONFIG = {user: {language: 'auto'}}; const esc = t => String(t); const CHAT_KEPT = /x^/, CHAT_ACT_REF = /x^/, CHAT_ACT_NOTES = /x^/, CHAT_ACT_IDEA = /x^/;"
          "const chatActVerb = () => '', CHAT_ACT_VERB_MANY = {}, CHAT_ACT_MANY = {}, CHAT_ACT_VERB_MANY_HE = {}, CHAT_ACT_MANY_HE = {}, CHAT_SAVE_HE = ''; const CHAT_ACT_LABELS = {'library.build': 'Library built'};" + src +
          "const g = k => ({a: k, n: 1, all: [k], key: k});"
          "const out = {chip: chatActGroupChip(g('idea.describe'), true), many: chatActGroupChip({a: 'idea.propose: x', n: 4, all: [], key: 'idea.propose'}, true),"
          " warn: chatWarnHTML(chatActLabel('library.build', true), '12 with issues', true), warnEn: chatWarnHTML(chatActLabel('library.build', false), 'x', false),"
          " net: chatActLabel('netlist.write:Main, notes', true), auto: chatIsHe('\u05e9\u05dc\u05d5\u05dd'), auto2: chatIsHe('hello')};"
          "CONFIG = {user: {language: 'he'}}; out.setHe = chatIsHe('hello'); CONFIG = {user: {language: 'en'}}; out.setEn = chatIsHe('\u05e9\u05dc\u05d5\u05dd'); return out; }")
    o = _run(js)
    for k in ("chip", "many", "warn"):
        assert not re.search(r"[A-Za-z]{4,}", re.sub(r'title="[^"]*"|</?\w+[^>]*>|12 with issues', "", o[k])), o[k]
    assert "applied with warnings" in o["warnEn"] and "הוחל עם אזהרות" in o["warn"]
    assert "(דף \u2068Main\u2069)" in o["net"]
    assert o["auto"] is True and o["auto2"] is False and o["setHe"] is True and o["setEn"] is False


def test_the_header_and_retry_of_a_failed_step_are_hebrew_in_a_hebrew_chat():
    """Retry sends its text as the student's next message and the server reads the reply language from it: in a Hebrew chat it must carry Hebrew."""
    m = re.search(r"btn\(he \? '([^']+)' : 'Retry', \{[^\n]*?text: \(he \? '([^']+)' : 'Run this again: '\)", CHAT_JS)
    assert m, "Retry is not language-aware"
    label, sent = (x.encode().decode("unicode_escape") for x in m.groups())
    assert re.search(r"[\u0590-\u05ff]", label) and re.search(r"[\u0590-\u05ff]", sent)
    bs = chr(92)
    assert "he ? `" + bs + "u05dc" + bs + "u05d0 " + bs + "u05d4" + bs + "u05db" + bs + "u05dc" in CHAT_JS and "`Not all of this happened:" in CHAT_JS


def _js_table(name):
    """A `const NAME = {'key': '<unicode escapes>'}` table of chat.js, as a dict of decoded strings."""
    body = CHAT_JS.split("const " + name + " = {", 1)[1].split("};", 1)[0]
    return {k: re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m.group(1), 16)), v) for k, v in re.findall(r"'([a-z_.]+)':\s*'([^']*)'", body)}


def test_the_js_and_python_hebrew_word_tables_do_not_drift_apart():
    """The same words are written in chat.js (chips) and turn_effects.py (the end line of the turn); one must not change without the other."""
    assert _js_table("CHAT_DONE_HE") == turn_effects._WORDS_HE
    assert _js_table("CHAT_NOT_RUN_HE") == turn_effects._NOT_RUN_HE


def _chip_sandbox():
    """The real chip code (tables, grouping, labels) of chat.js, with only the page's own globals stubbed."""
    return ("let CONFIG = null, S = {chat: []}; const esc = t => String(t); "
            + "const CHAT_ACT_LABELS" + CHAT_JS.split("const CHAT_ACT_LABELS", 1)[1].split("onAct('chat-act-notes'", 1)[0]
            + _is_he() + "const CHAT_DONE_HE" + CHAT_JS.split("const CHAT_DONE_HE", 1)[1].split("/* A notice about files", 1)[0]
            + "function chatConvIsHe" + CHAT_JS.split("function chatConvIsHe", 1)[1].split("function msgHTML", 1)[0])


def _chips(applied, history_text, he=True):
    """The chips text of a result under a conversation; `he` forced on or decided from the typed history."""
    js = ("() => {" + _chip_sandbox() + f"S = {{chat: [{{role: 'user', text: {history_text!r}}}]}};"
          f"const he = {'true' if he else 'chatConvIsHe(S.chat)'};"
          f"return chatActsGrouped({applied!r}, {{}}).map(g => {{ const h = chatActGroupChip(g, he); return h.replace(/<[^>]*>/g, ''); }}); }}")
    return _run(js)


def test_a_hebrew_kept_requirement_does_not_say_added():
    kept = "idea.propose: r1 is unchanged: it already says this"
    (one,) = _chips([kept], "שלום")
    assert "נוספ" not in one and "כבר קיימת" in one and "r1" in one
    (many,) = _chips([kept, kept.replace("r1", "r2"), kept.replace("r1", "r3")], "שלום")
    assert "נוספ" not in many and "×" not in many and "3" in many and "כבר קיימות" in many


def test_a_hebrew_constraint_remove_says_removed_and_keeps_save_to_confirm():
    (one,) = _chips(["idea.constrain: remove h1"], "שלום")
    assert "הוסר" in one and "שמור בדף הרעיון כדי לאשר" in one and "הוצע" not in one
    (upd,) = _chips(["idea.constrain: update h1 (proposed; the student confirms with Save)"], "שלום")
    assert "שונה" in upd and "שמור בדף הרעיון כדי לאשר" in upd
    (many,) = _chips(["idea.constrain: remove h1", "idea.constrain: remove h2"], "שלום")
    assert "2" in many and "הוסרו" in many and "הוצע" not in many and "שמור בדף הרעיון כדי לאשר" in many


def test_a_hebrew_bom_chip_names_the_part_and_each_one_stays_its_own_button():
    chips = _chips(["bom.propose: R1 100k", "bom.propose: C7 10uF"], "שלום")
    assert len(chips) == 2 and "R1" in chips[0] and "C7" in chips[1]
    js = ("() => {" + _chip_sandbox() + "return chatActChip('bom.propose: R1 100k', 'ok', 'x', true); }")
    assert 'data-ref="R1"' in _run(js)


def test_a_hebrew_requirement_chip_keeps_its_text_in_an_isolate():
    (c,) = _chips(["idea.propose: Use USB-C power"], "שלום")
    assert c.startswith("נוספה דרישה: \u2068Use USB-C power\u2069")
    (en,) = _chips(["idea.propose: Use USB-C power"], "hello", he=False)
    assert en == "Idea proposal: Use USB-C power"


def test_a_button_note_with_english_text_gets_hebrew_chips_from_the_typed_history():
    """The note of a step button is the server's English sentence to the agent: the chip language comes from what the student typed."""
    note = "idea.propose: Use USB-C power"
    he = _chips([note], "שלום, תצייר", he=False)
    assert he and not he[0].startswith("Idea") and "נוספה דרישה" in he[0]
    assert _chips([note], "please draw", he=False) == ["Idea proposal: Use USB-C power"]
    branch = CHAT_JS.split("m.by === 'button'", 1)[1].split("return chips ?", 1)[0]
    assert "chatConvIsHe(S.chat)" in branch and "chatIsHe(m.text)" not in branch
