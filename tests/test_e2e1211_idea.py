"""E2E 11/12 E-#7: one count of idea proposals (server), one instruction, guesses say they do not block."""
import pathlib
import re

import stages

UI = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"


def _all():
    return [stages._stage(i, "clean", "", "", 0, next_={"label": "x", "act": "go:" + i}) for i in stages.ORDER]


def _idea_item(model):
    return next(n for n in stages.derive_now(model, _all(), 0) if n["id"] == "idea:waiting")


def test_count_is_the_one_the_page_accepts():
    # what Accept all acts on: proposed requirements + a proposed description + constraints not yet confirmed
    idea = {"agreed": [{"topic": "A", "text": "a", "status": "proposed"}, {"topic": "B", "text": "b", "status": "proposed"},
                       {"topic": "C", "text": "c", "status": "confirmed"}],
            "goal": "A logger", "goal_status": "proposed",
            "constraints": {"items": [{"kind": "mounting_hole", "id": "h", "diameter_mm": 3, "inset_mm": 4, "status": "proposed"}]}}
    it = _idea_item({"idea": idea, "idea_draft": {"active": True, "changes": 20}})
    assert it["n"] == 4 and it["what"].startswith("4 idea proposals")
    assert "20" not in it["what"]


def test_raw_change_count_is_never_shown():
    it = _idea_item({"idea": {"agreed": [{"topic": "C", "text": "c", "status": "confirmed"}]}, "idea_draft": {"active": True, "changes": 20}})
    assert it["n"] == 0 and "20" not in it["what"] and "not saved" in it["what"].lower()


def test_one_instruction_wording():
    it = _idea_item({"idea": {"agreed": [{"topic": "A", "text": "a", "status": "proposed"}]}})
    assert "saves the draft" in it["why"] and "then save" not in it["why"].lower()


def test_page_header_reads_the_server_count():
    js = (UI / "views" / "idea.js").read_text(encoding="utf-8")
    fn = re.search(r"function ideaOpenCount\(\)[^\n]*\n", js).group(0)
    assert "nowRecord('idea:waiting')" in fn


def test_guess_notice_says_it_does_not_block():
    js = (UI / "views" / "idea.js").read_text(encoding="utf-8")
    assert "do not stop you" in js


def test_blocked_line_names_the_pages_own_next_not_the_now_item():
    import serve
    m = {"now": [{"what": "4 idea proposals waiting", "page": "idea", "why": "Accept them"}]}
    nxt = {"to": "sch", "label": "Next: Schematic", "blocked": True, "why": "Add parts to the BOM first."}
    out = serve.chat_now_ask("hi", nxt, m)
    assert "4 idea proposals waiting" in out.split("]")[0]          # the one thing to do now
    blocked = [l for l in out.splitlines() if "greyed out" in l][0]
    assert "Next: Schematic" in blocked and "4 idea proposals" not in blocked and "Add parts to the BOM first." in blocked


def test_chat_payload_keeps_the_pages_own_next():
    js = (UI / "chat.js").read_text(encoding="utf-8")
    assert "payload.next_step = {to: ns.to, label: ns.label, blocked: !!ns.blocked, why: ns.why || ''}" in js


def test_page_next_button_says_what_the_header_says():
    import json
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = (UI / "shell.js").read_text(encoding="utf-8")
    fn = re.search(r"function nextStepOf\(id\) \{.*?\n\}\nfunction nextStepRaw\(id\) \{.*?\n\}\n", src, re.S).group(0)
    prog = ("let S = {now: [{what: 'Propose the parts', page: 'bom', blocks: false}], totals: {lines: 3}};"
            "const nowList = () => S.now; const stageOf = () => ({next: {label: 'Next: BOM', act: 'go:bom'}});"
            "const bomLibraryOpen = () => false; const STAGES = [['idea','Idea'],['bom','BOM']];" + fn
            + "console.log(JSON.stringify([nextStepOf('idea'), (S.now[0].page = 'rules', nextStepOf('idea'))]));")
    out = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=60).stdout)
    assert out[0]["label"] == "Propose the parts" and out[1]["label"] == "Next: BOM"
