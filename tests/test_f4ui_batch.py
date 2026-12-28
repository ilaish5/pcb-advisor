"""f4ui batch: pins header items, chat step words, sticky proposal buttons, no 'null' project, one Layout notice."""
import re
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"


def _t(p):
    return (UI / p).read_text(encoding="utf-8")


def test_more_menu_items_carry_now_id_and_open_pins_chip():
    s = _t("js/shell.js")
    assert "nowid: w.id" in s
    assert "if (d.nowid && typeof naOpenNow === 'function') naOpenNow(d.to, d.nowid);" in s and "function naOpenNow" in _t("js/kit.js")      # any Now item opens the notice that answers it (16/12, C48)


def test_chat_internal_reasons_and_raw_steps_mapped():
    s = _t("js/chat.js")
    assert "function chatInternalWhy" in s and "function chatScrubRawSteps" in s
    assert "m = {...m, text: chatScrubRawSteps(m.text, he)}" in s
    assert re.search(r"why = chatInternalWhy\(why, he\);\s*\n\s*if \(!he\)", s)


def test_batch_card_buttons_above_table_and_sticky():
    s = _t("js/chat.js")
    assert "propActsHTML(ps.map(p => p.id), lead) + propListHTML(ps, 'ptbl-chat')" in s
    assert ".prop.batch>.prop-acts{position:sticky" in _t("styles/base.css")


def test_no_literal_null_project():
    c = _t("js/core.js")
    assert "!== 'null'" in c and "...(PROJECT && PROJECT !== 'null'" in c


def test_stage_next_button_does_not_repeat_the_chip():
    s = _t("js/shell.js")
    assert "run ? String(n.label).trim()" in s and "btn(words, {kind: 'pri'" in s and "'Go to ' + STAGE_TITLES[n.to], {kind" not in s and "const dup = v.go && nextHtml" in s


def test_no_hebrew_literals_in_new_js():
    for f in ("js/shell.js", "js/chat.js", "js/core.js"):
        assert not re.search(r"[\u0590-\u05ff]", _t(f)), f


def test_run_button_says_the_action_and_notice_go_opens_pins_chip():
    s = _t("js/shell.js")
    assert "run, nowid: n.id" in s
    assert "nowid: id, title: v.why" in s
    p = _t("js/views/pins.js")
    assert "nowChip('bom:pins', 'bom'" in p and "NA_OPEN.bom" not in p
