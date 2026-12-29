"""UX sign-off round 5/12, fixer F-ui: page text must match the real state. Real server, real Chromium (skipped where there is none)."""
import json
import re
import os
import threading

import pytest

CHROME = "/opt/pw-browsers/chromium"
VIEWPORTS = [(1366, 768), (1024, 700)]


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    monkeypatch.setattr(serve, "recheck_async", lambda project, key: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def browser():
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


def _open(browser, server, project, page, size=(1366, 768)):
    pg = browser.new_page(viewport={"width": size[0], "height": size[1]})
    pg.goto(f"{server}/?project={project}&page={page}")
    pg.wait_for_selector("#nav .nitem")
    return pg


def _text(pg, sel):
    pg.wait_for_selector(sel)
    pg.wait_for_timeout(800)
    return pg.inner_text(sel)


# ---------------------------------------------------------------- X5
def test_x5_outputs_never_says_requirements_are_met_when_the_board_was_not_measured(server, empty, browser):
    pg = _open(browser, server, "empty", "outputs")
    # f8027498 (16/12): the "Before you order" card is the panel of a chip of the notice line (in "N more" when the line is full): open it
    pg.wait_for_selector("section.out-ready", state="attached")
    if not pg.locator('.pv-status [data-act="pv-chip"][data-k="out:ready"]').is_visible():
        pg.click('.pv-status [data-k="more"]')
    pg.locator('[data-act="pv-chip"][data-k="out:ready"]:visible').first.click()
    card = _text(pg, "section.out-ready")
    assert "is met" not in card and "are met" not in card and "every confirmed requirement" not in card
    assert "requirement" in card.lower()            # the line is still there (the acceptance oracle looks for "condition|requirement")
    pg.close()


def test_x5_the_server_says_how_many_requirements_there_are(empty):
    import readiness
    assert readiness.summary(empty)["requirement_total"] == 0


# ---------------------------------------------------------------- H19
def _approve_parts(project, n=3):
    """Approved BOM lines the way the app writes them: lines of bom-log.jsonl (the idea is confirmed)."""
    import store
    log = store.pdir(project) / "bom-log.jsonl"
    with open(log, "a", encoding="utf-8") as f:
        for i in range(n):
            f.write(json.dumps({"ts": "2026-12-05T16:30:00", "line": f"R{i + 1}", "changes": {"refs": [f"R{i + 1}"], "mpn": f"RES-{i}", "value": "1k"}}) + "\n")


def test_h19_schematic_after_approved_parts_offers_the_draw_request_not_the_bom(server, empty, browser):
    _approve_parts(empty)
    pg = _open(browser, server, "empty", "sch")
    pg.wait_for_selector(".empty")
    pg.wait_for_timeout(800)
    labels = [b.inner_text().strip() for b in pg.query_selector_all("#view button")]
    assert "Review the BOM" not in labels, labels
    assert "Ask the agent to draw the schematic" in labels, labels
    assert "chosen" in pg.inner_text(".empty h2 + p")
    sent = []
    pg.route(re.compile(r"/api/chat(\?|$)"), lambda route: (sent.append(route.request.post_data), route.fulfill(status=200, content_type="application/json", body='{"error":"stub"}')))
    pg.click('[data-act="sch-ask-draw"]')
    pg.wait_for_timeout(1500)
    assert sent and "draw the schematic" in sent[0].lower()
    pg.close()


def test_h19_without_parts_the_schematic_can_still_be_started_from_its_own_page(server, empty, browser):
    pg = _open(browser, server, "empty", "sch")
    pg.wait_for_selector(".empty")
    assert "You can start here" in pg.inner_text(".empty") and "once the parts" not in pg.inner_text(".empty")
    pg.click('.empty [data-act="chat-describe"]')                      # nothing written yet: the chat opens, ready to type in
    assert pg.evaluate("document.activeElement && document.activeElement.id") == "input"
    sent = []
    pg.route(re.compile(r"/api/chat(\?|$)"), lambda route: (sent.append(route.request.post_data), route.fulfill(status=200, content_type="application/json", body='{"error":"stub"}')))
    pg.evaluate("S.idea.goal = 'A 555 blinker'; renderCenter(true)")
    pg.click('.empty [data-act="ask-agent"]')                          # an idea is written: one click asks for the sheet and its parts
    pg.wait_for_timeout(1200)
    assert sent and "Draw the schematic for the idea" in sent[0] and "parts" in sent[0]
    pg.close()


# ---------------------------------------------------------------- H2
def _link_missing_altium(project):
    import store
    f = store.pdir(project) / "project.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["altium"] = {"project_file": r"C:\Users\Public\Documents\Altium\Board\Board.PrjPcb", "pcb_file": r"C:\Users\Public\Documents\Altium\Board\Board.PcbDoc", "outputs_dir": ""}
    f.write_text(json.dumps(d), encoding="utf-8")


@pytest.mark.parametrize("size", VIEWPORTS)
def test_h2_layout_names_the_real_cause_when_the_linked_files_are_not_on_this_computer(server, empty, browser, size):
    _link_missing_altium(empty)
    pg = _open(browser, server, "empty", "pcb", size)
    pg.wait_for_selector(".pcb-empty-state")
    pg.wait_for_timeout(500)
    text = pg.inner_text(".pcb-empty-state")
    assert "not on this computer" in text and "Board.PrjPcb" in text
    assert "File > New > PCB" not in text and "has no .PcbDoc" not in text
    pg.close()


# ---------------------------------------------------------------- X8
HDR = "() => [...document.querySelectorAll('#view .vh .vh-next button, #view .vh .acts button.pri')].map(b => b.innerText.trim()).filter(Boolean)"


@pytest.mark.parametrize("page", ["pcb", "rules", "outputs", "checks"])
@pytest.mark.parametrize("size", VIEWPORTS)
def test_x8_a_page_that_has_not_started_shows_one_next_step_in_its_header(server, empty, browser, page, size):
    pg = _open(browser, server, "empty", page, size)
    pg.wait_for_selector("#view .vh")
    pg.wait_for_timeout(1200)
    steps = pg.evaluate(HDR)
    assert len(steps) == 1, steps                      # the project's own first step; no "Next: <stage>" beside it
    assert not any(s.startswith("Next:") for s in steps), steps
    pg.close()


def test_x8_bom_does_not_offer_build_library_twice(server, empty, browser):
    _approve_parts(empty)
    pg = _open(browser, server, "empty", "bom")
    pg.wait_for_selector("#view .vh")
    pg.wait_for_timeout(1200)
    labels = [b.inner_text().strip() for b in pg.query_selector_all("#view .vh button")]
    assert labels.count("Build library") == 1 and "Next: Build library" not in labels, labels
    pg.close()


# ---------------------------------------------------------------- H11
def _confirmed_idea_with_draft(project, draft=True, saved_change=False):
    import store
    item = {"topic": "Power input", "text": "Powered from USB-C 5 V", "status": "confirmed", "by": "student", "ts": 1}
    idea = {"goal": "A desk timer", "agreed": [item], "confirmed": True, "confirmed_at": "2026-12-05T16:00:00"}
    store.save_idea(project, idea)
    if draft or saved_change:
        d = store.load_idea_working(project)
        d["agreed"] = [{"topic": "Power input", "text": "Battery powered, 3.7 V cell (assumed)", "status": "proposed", "by": "agent", "ts": 2, "assumed": True}]
        store.save_idea_draft(project, d)
    if saved_change:
        store.save_idea_from_draft(project)


@pytest.mark.parametrize("mode", ["draft", "saved"])
def test_h11_a_confirmed_idea_changed_since_offers_confirm_again_and_no_next_bom(server, empty, browser, mode):
    _confirmed_idea_with_draft(empty, draft=mode == "draft", saved_change=mode == "saved")
    pg = _open(browser, server, "empty", "idea")
    pg.wait_for_selector("#view .vh")
    pg.wait_for_timeout(1200)
    labels = [b.inner_text().strip() for b in pg.query_selector_all("#view .vh button")]
    assert "Confirm again" in labels and "Next: BOM" not in labels, labels
    meta = pg.inner_text("#view .vh .meta")
    assert "confirmed" in meta or "changed since confirm" in meta
    pg.close()


def test_h11_a_confirmed_idea_with_no_change_still_offers_next_bom_only(server, empty, browser):
    _confirmed_idea_with_draft(empty, draft=False)
    pg = _open(browser, server, "empty", "idea")
    pg.wait_for_selector("#view .vh")
    pg.wait_for_timeout(1200)
    labels = [b.inner_text().strip() for b in pg.query_selector_all("#view .vh button")]
    # 16/12: the Next of a confirmed idea is the header's Now ("Next: BOM" only while there is none)
    assert "Confirm again" not in labels, labels
    assert pg.query_selector("#view .vh-next [data-act='stage-next'], #view .vh-next [data-act='idea-next']"), labels
    pg.close()


# ---------------------------------------------------------------- H13
ASK = {"role": "agent", "ts": "100", "text": "Which battery?", "asks": [{"question": "איזו סוללה?", "options": ["CR2032", "LiPo"]}]}


def _idea_with_chat(browser, server, project, chat):
    pg = _open(browser, server, project, "idea")
    pg.wait_for_selector("#view .vh")
    pg.wait_for_timeout(800)
    pg.evaluate("c => { S.chat = c; ideaRedraw(); }", chat)
    pg.wait_for_timeout(300)
    return pg


def test_h13_a_question_card_stays_when_the_student_asks_something_else_first(server, empty, browser):
    chat = [ASK, {"role": "user", "ts": "101", "text": "כמה זה יעלה?"}, {"role": "agent", "ts": "102", "text": "There is no BOM yet."}]
    pg = _idea_with_chat(browser, server, "empty", chat)
    assert pg.locator(".idea-questions").count() == 1
    assert "איזו סוללה?" in pg.inner_text(".idea-questions")
    pg.close()


def test_h13_the_card_goes_when_the_question_is_answered_or_dismissed(server, empty, browser):
    for answer in ("LiPo", "a 3.7 V cell"):
        pg = _idea_with_chat(browser, server, "empty", [ASK, {"role": "user", "ts": "101", "text": answer}])
        assert pg.locator(".idea-questions").count() == 0, answer
        pg.close()
    pg = _idea_with_chat(browser, server, "empty", [ASK, {"role": "user", "ts": "101", "text": "Why?"}])
    assert pg.locator(".idea-questions").count() == 1
    pg.click('.idea-questions [data-act="idea-q-dismiss"]')
    pg.wait_for_timeout(300)
    assert pg.locator(".idea-questions").count() == 0
    pg.close()
