"""E2E 21/12 (c): source checks for the ten UI fixes (the node tests run the JS blocks alone; these read the sources)."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
sys.path.insert(0, str(ROOT / "scripts"))


def js(name):
    return (UI / "js" / name).read_text(encoding="utf-8")


def css(name):
    return (UI / "styles" / name).read_text(encoding="utf-8")


def test_1_one_count_and_the_bom_card_in_one_place():
    chat = js("chat.js")
    assert "function chatIdeaTotalLabel" in chat and "nowRecord('idea:waiting')" in chat
    assert "typeof chatIdeaTotalLabel === 'function'" in chat and "typeof chatIdeaLink === 'function'" in chat      # node runs the chip block alone
    assert "function propBomLinkHTML" in chat and "Review on the BOM page" in chat and "nowid: 'bom:proposals'" in chat


def test_2_one_path_to_confirm_the_idea():
    idea, chat = js("views/idea.js"), js("chat.js")
    for gone in ("Accept all and save", "act: 'accept-save'", "Mark all guesses as checked", "act: 'draft-save'"):
        assert gone not in idea, gone
    assert "act: 'chat-confirm-idea'" not in chat and "Confirm it on the Idea page" not in chat
    assert "Accept all (" in idea and "act: 'accept-all'" in idea


def test_3_findings_in_chat_text_are_named_by_their_words():
    chat, kit = js("chat.js"), js("kit.js")
    assert "typeof chatFindingWords === 'function'" in chat and "function chatFindingWords" in chat and "typeof lgName === 'function'" in chat
    body = kit[kit.index("function lgName"):]
    body = body[:body.index("\n}\n")]
    assert "(${id})" not in body


def test_4_the_bom_proposal_table_is_not_a_small_scroll_box():
    base, kit = css("base.css"), js("kit.js")
    assert ".bom-pend .ptbl-wrap{max-height:none;overflow:visible}" in base and "ptbl-no-" in kit
    assert ".pv-status-panel:has(.bom-pend){max-height:64vh}" in base


def test_5_the_bom_status_cell_is_stacked():
    assert 'class="c-st"><div class="st-stack">' in js("views/bom.js")
    assert ".st-stack{display:flex;flex-direction:column" in css("bom.css")


def test_6_agent_line_has_its_row_and_propose_is_disabled_while_it_works():
    assert ".pv>.vh .vh-t>.vh-agent{flex:0 0 100%" in css("previews.css")
    bom, chat = js("views/bom.js"), js("chat.js")
    assert "disabled: true, why: 'The agent is already working" in bom and "typeof pending !== 'undefined' && pending" in bom
    assert "pageAgentWas" in chat


def test_7_an_unrun_erc_comes_before_layout_in_next():
    import stages
    stage = lambda sid, st, nxt=None: {"id": sid, "state": st, "next": nxt or {}, "reason": "", "severity": ""}   # noqa: E731
    stages_list = [stage("sch", "in_progress", {"label": "Run ERC", "act": "go:sch", "run": "erc"}),
                   stage("pcb", "not_started", {"label": "Route the board", "act": "go:pcb"})]
    now = stages.derive_now({"idea": {"confirmed": True}}, stages_list, 0)
    assert now and now[0]["page"] == "sch" and now[0]["what"] == "Run ERC"


def test_8_notes_the_student_cannot_act_on_are_not_shown_or_repeated():
    serve = (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "turn_effects.contract_line(lang)" not in serve
    chat = js("chat.js")
    assert "denied command was not run again" in chat and "seenNote" in chat
    assert "named in the reply but in no BOM line" in chat and "add it to the line's refs" in chat


def test_9_the_size_the_agent_says_is_the_servers():
    import turn_truth
    assert turn_truth.fix_board_size("The board is too small: try about 55 x 45 mm.", [65, 50]) == "The board is too small: try about 65 x 50 mm."
    assert turn_truth.fix_board_size("Try about 50 x 65 mm.", [65, 50]) == "Try about 50 x 65 mm."
    assert turn_truth.fix_board_size("U1 is about 18 x 10 mm.", [65, 50]) == "U1 is about 18 x 10 mm."      # a part's size is not the board's
    assert turn_truth.fix_board_size("Try about 55 x 45 mm.", None) == "Try about 55 x 45 mm."
    assert "fix_board_size" in (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")


def test_10_the_outputs_gate_does_not_say_its_own_next():
    out = js("views/outputs.js")
    body = out[out.index("function outWhyWords"):]
    body = body[:body.index("\n}\n")]
    assert "Next:" in body and "replace(" in body
