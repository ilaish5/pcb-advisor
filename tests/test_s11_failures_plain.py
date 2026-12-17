"""Cloud round 4/12, stream 11: a failure is said plainly, in the page, and it stays long enough to read (N6, N5, N9, W4, W8, N7).
Real server, real route, real Chromium (skipped where there is none)."""
import json
import os
import pathlib
import sys
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
CHROME = "/opt/pw-browsers/chromium"
VIEWPORTS = [(1366, 768), (1024, 700)]
HEBREW = "הבדיקה נכשלה: החיבור נדחה"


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


def _open(browser, server, project, w=1366, h=768, page=None):
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project={project}")
    pg.wait_for_selector("#nav [data-nav]")
    if page:
        pg.click(f'[data-nav="{page}"]')
    return pg


# ------------------------------------------------------------------ N6 (P0-4): one way to show a failure
RAW = "Network error: [Errno 111] Connection refused"


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_n6_a_failure_has_a_bold_title_one_sentence_and_the_raw_text_behind_details(server, empty, browser, w, h):
    pg = _open(browser, server, "empty", w, h)
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'Stock was not checked'})", [RAW])
    t = pg.locator("#toast")
    assert t.is_visible()
    title = t.locator(".toast-title")
    assert title.inner_text() == "Stock was not checked"
    assert int(title.evaluate("e => getComputedStyle(e).fontWeight")) >= 600
    shown = t.inner_text()                      # what the student sees first: Details is closed
    assert "Errno" not in shown and "Network error" not in shown
    assert "Check that it is running" in shown       # what to do next, in words
    assert t.locator("details").get_attribute("open") is None
    t.locator("summary").click()
    assert RAW in t.locator(".toast-raw").inner_text()        # word for word
    assert t.evaluate("e => e.getBoundingClientRect().bottom <= innerHeight && e.getBoundingClientRect().left >= 0")


@pytest.mark.parametrize("raw, words", [
    ("[Errno 111] Connection refused", "did not answer"),
    ("HTTPSConnectionPool(host='x.example', port=443): Read timed out. (read timeout=10)", "too long"),
    ("<urlopen error [Errno -2] Name or service not known>", "address could not be found"),
    ("HTTP Error 503: Service Unavailable", "error"),
    ("[WinError 32] The process cannot access the file because it is being used by another process: 'C:\\\\p\\\\x.IntLib'", "in use"),
    ("Traceback (most recent call last): File \"a.py\", line 3", "Something went wrong"),
])
def test_n6_a_raw_error_is_never_the_visible_sentence(server, empty, browser, raw, words):
    pg = _open(browser, server, "empty")
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'The library was not built'})", [raw])
    shown = pg.locator("#toast").inner_text()
    for bad in ("Errno", "WinError", "Traceback", ".py", "C:\\", "HTTP Error"):
        assert bad not in shown, shown
    assert words in shown
    pg.locator("#toast summary").click()
    assert raw in pg.locator("#toast .toast-raw").inner_text()


def test_n6_the_failure_stays_past_15_s_until_dismissed_and_a_short_success_does_not_cover_it(server, empty, browser):
    pg = _open(browser, server, "empty")
    pg.evaluate("toast('Could not archive the project', null, {bad: true})")
    pg.evaluate("toast('Copied')")                       # a success toast does not wipe a failure
    pg.wait_for_timeout(16000)
    assert pg.locator("#toast").is_visible() and "Could not archive the project" in pg.locator("#toast").inner_text()
    pg.locator("#toast .toast-x").click()
    assert not pg.locator("#toast").is_visible()
    pg.evaluate("toast('Copied')")                       # and a success still goes by itself
    assert pg.locator("#toast").is_visible() and "toast-title" not in pg.locator("#toast").inner_html()


def test_n6_a_failed_server_route_reaches_the_student_as_a_titled_failure(server, empty, browser):
    """The real route: an unsupported rule kind. The server's own error is the text behind Details."""
    pg = _open(browser, server, "empty")
    pg.evaluate("api('/api/rules/extra', {name: 'R1', kind: 'KindZq', scope1: 'All', scope2: 'All', values: {}}).catch(() => {})")
    pg.wait_for_selector("#toast .toast-title")
    t = pg.locator("#toast")
    assert t.locator(".toast-title").inner_text() == "The rule was not saved"
    pg.locator("#toast summary").click()
    assert "KindZq" in t.locator(".toast-raw").inner_text() or "kind" in t.locator(".toast-raw").inner_text().lower()


def test_n6_a_hebrew_failure_is_laid_out_right_to_left_and_not_clipped(server, empty, browser):
    pg = _open(browser, server, "empty")
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'הספרייה לא נבנתה'})", [HEBREW])
    t = pg.locator("#toast")
    assert t.locator(".toast-title").evaluate("e => getComputedStyle(e).direction") == "rtl"
    box = t.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 1366
    t.locator("summary").click()
    assert HEBREW in t.locator(".toast-raw").inner_text()


# ------------------------------------------------------------------ N5 (P0-2): "no progress" and the end of a stock check
def _bom_project(name, n=2, no_mpn=0):
    import project as pm
    import store
    pm.create(name, title=name)
    for i in range(n + no_mpn):
        r = store.propose_bom(name, f"X{i + 1}", {"refs": [f"R{i + 1}"], "value": "10k", "description": "resistor", "package": "0603",
                                                  "mpn": f"RC0603FR-0710KL{i}" if i < n else ""}, reason="t", new=True)
        store.decide(name, r["id"], "approved")
    return name


def test_n5_the_server_reports_idle_seconds_from_the_turns_last_event(home):
    import time
    import serve
    key = ("idle-demo", "s1")
    turn = serve._new_turn()
    turn["last"] = time.time() - 70           # the engine showed its last step 70 s ago
    with serve.TURNS_LOCK:
        serve.TURNS[key] = turn
    try:
        p = serve.turn_progress(key)
    finally:
        serve._turn_end(key)
    assert p["running"] and 69 <= p["idle_seconds"] <= 72


def test_n5_a_turn_quiet_for_60_s_says_no_progress_with_the_last_step_and_not_before(server, empty, browser):
    pg = _open(browser, server, "empty")
    pg.evaluate("""() => { pending = true; chatSince = Date.now() - 80000; chatProgAt = Date.now();
      chatProg = {running: true, seconds: 80, idle_seconds: 12, current: 'Reading the datasheet', steps: []}; renderComposer(); chatTick(); }""")
    assert not pg.locator("#chat-idle").is_visible()               # 12 s of quiet is not "no progress"
    pg.evaluate("() => { chatProg = {running: true, seconds: 80, idle_seconds: 75, current: 'Reading the datasheet', steps: []}; chatProgAt = Date.now(); chatTick(); }")
    t = pg.locator("#chat-idle").inner_text()
    assert t.startswith("No progress for 7") and "Still running: Reading the datasheet" in t and "press Stop" in t
    pg.evaluate("() => { chatProg = {running: true, seconds: 81, idle_seconds: 0, current: 'Searching', steps: []}; chatProgAt = Date.now(); chatTick(); }")
    assert not pg.locator("#chat-idle").is_visible()               # a new step clears it


def _stock(pg, answer):
    pg.route("**/api/skill*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(answer)))
    pg.evaluate("bomCheckStock()")
    pg.wait_for_selector(".pv-status .bom-stock-end")
    return pg.locator(".pv-status .bom-stock-end").inner_text()        # f8027498: the chip of the line (its twin in "N more" stays hidden)


def test_n5_a_stock_check_ends_with_one_message_saying_what_was_and_was_not_checked(server, home, browser):
    _bom_project("stk", n=2, no_mpn=1)
    pg = _open(browser, server, "stk", page="bom")
    state = pg.evaluate("api('/api/state')")
    # the end words are the server's ONE count of the check (check_availability.stock_count, result.count), here as the server sends it
    ok = {"state": state, "result": {"results": [{"line": "X1", "supplier": "LCSC", "stock": 5}, {"line": "X2", "supplier": "LCSC", "stock": 9}],
                                     "count": {"lines": 3, "in_stock": 2, "short": 0, "looked_up": 2, "no_part_number": 1, "no_answer": 0}}}
    t = _stock(pg, ok)
    assert "Stock checked: 2 in stock, 0 short, 1 unknown" in t and "Looked up 2 of 3 lines (1 has no part number yet)" in t, t
    pg.reload()
    pg.wait_for_selector(".pv-status .bom-stock-end")                   # still there after a reload
    assert "Stock checked: 2 in stock" in pg.locator(".pv-status .bom-stock-end").inner_text()


def test_n5_a_half_answered_and_a_refused_check_name_who_did_not_answer(server, home, browser):
    _bom_project("stk2", n=2)
    pg = _open(browser, server, "stk2", page="bom")
    state = pg.evaluate("api('/api/state')")
    half = {"state": state, "result": {"results": [{"line": "X1", "supplier": "LCSC", "stock": 5}, {"line": "X1", "supplier": "Mouser", "error": "down"}],
                                       "count": {"lines": 2, "in_stock": 1, "short": 0, "looked_up": 1, "no_part_number": 0, "no_answer": 1}}}
    t = _stock(pg, half)
    assert "Looked up 1 of 2 lines" in t and "Mouser did not answer" in t and "1 line with a part number has no stock answer yet" in t, t
    pg.unroute("**/api/skill*")
    none = {"state": state, "result": {"results": [{"line": "X1", "supplier": "LCSC", "error": "Network error: [Errno 111] Connection refused"}],
                                       "count": {"lines": 2, "in_stock": 0, "short": 0, "looked_up": 0, "no_part_number": 0, "no_answer": 2}}}
    pg.route("**/api/skill*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(none)))
    pg.evaluate("bomCheckStock()")
    pg.wait_for_function("document.querySelector('.pv-status .bom-stock-end') && /not checked/.test(document.querySelector('.pv-status .bom-stock-end').innerText)")
    assert "Errno" not in pg.locator(".pv-status .bom-stock-end").inner_text()


def test_n5_a_stock_check_that_hangs_says_no_progress_after_60_s(server, home, browser):
    _bom_project("stk3", n=2)
    pg = _open(browser, server, "stk3", page="bom")
    pg.route("**/api/skill*", lambda r: None)          # the request never answers
    pg.evaluate("() => { bomCheckStock(); }")          # not awaited: it never ends
    pg.wait_for_selector("#bom-stock-run")
    assert "No progress" not in pg.locator("#bom-stock-run").inner_text()
    pg.evaluate("bomStockRun.since -= 61000")           # the same clock, 61 s later
    pg.wait_for_function("/No progress for 6\\d s/.test(document.querySelector('#bom-stock-run').innerText)", timeout=5000)
    assert "Still running" in pg.locator("#bom-stock-run").inner_text()


# ------------------------------------------------------------------ W4: the "Check qty" warning is whole in the chat card
def _card_project(name):
    import project as pm
    import session
    import store
    pm.create(name, title=name)
    store.propose_bom(name, "X1", {"refs": ["R1"], "value": "100nF", "description": "capacitor", "package": "0603", "mpn": "CC0603KRX7R9BB104",
                                   "role": "Decoupling caps for VDD"}, reason="four 100nF caps, one per VDD pin", new=True)
    store.propose_bom(name, "X2", {"refs": ["R9"], "value": "1k", "description": "resistor", "package": "0603", "mpn": "RC0603FR-071KL",
                                   "role": "נגדי LED"}, reason="ארבע נורות LED, נגד לכל נורה, ולכן ארבעה נגדים", new=True)
    ps = store.proposals(name)
    session.append(name, session.current(name, None), {"role": "agent", "ts": "2026-12-04T10:00:00", "text": "Two parts proposed.", "proposals": [p["id"] for p in ps]})
    return {p["line"]: p for p in ps}


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_w4_the_check_qty_warning_is_readable_in_the_proposal_table_hebrew_too(server, home, browser, w, h):
    ps = _card_project("w4")
    warning = ps["X1"]["count_warning"]
    assert warning.startswith("role suggests 4 parts")
    pg = _open(browser, server, "w4", w, h, page="bom")
    pg.wait_for_selector(".ptr-warn >> visible=true")
    rows = pg.evaluate("""() => { return [...document.querySelectorAll('.ptr-warn, .ptr-reason')].filter(e => e.getBoundingClientRect().width > 0).map(e => { const r = e.getBoundingClientRect(), wrap = e.closest('.ptbl-wrap').getBoundingClientRect();
        return {text: e.innerText, left: r.left, right: r.right, wl: wrap.left, wr: wrap.right, clipped: e.scrollWidth > e.clientWidth + 1, dir: getComputedStyle(e).direction}; }); }""")
    assert any(warning in r["text"] for r in rows), rows                   # the whole sentence, not "Chec"
    for r in rows:
        assert r["left"] >= r["wl"] - 1 and r["right"] <= r["wr"] + 1 and not r["clipped"], r      # inside the card's visible width
    heb = [r for r in rows if "נורה" in r["text"]]
    assert heb and heb[0]["dir"] == "rtl"


# ------------------------------------------------------------------ W8: a question with no choices has a box and is counted
def test_w8_a_question_without_choices_has_a_text_box_and_counts_in_send_n_answers(server, home, browser, monkeypatch):
    import project as pm
    import serve
    import session
    pm.create("w8", title="w8")
    sess = session.current("w8", None)
    session.append("w8", sess, {"role": "agent", "ts": "2026-12-04T10:00:00", "text": "Two things I need.",
                                "asks": [{"question": "Which supply voltage should the board use?", "options": []},
                                         {"question": "Is USB power enough?", "options": ["Yes", "No"]}]})
    got = []

    def respond(model, message, history, backend=None, timeout=None, on_event=None, cancel=None, **_kw):
        got.append(message)
        return {"reply": "Noted.", "actions": [], "steps": [], "provider": "fake", "seconds": 1, "usage": {}}

    monkeypatch.setattr(serve.agent, "respond", respond)
    pg = _open(browser, server, "w8", page="idea")
    pg.wait_for_selector(".idea-questions")
    box = pg.locator(".idea-q-in")
    assert box.count() == 1 and "voltage" in box.get_attribute("aria-label")      # the choice-less question has its own box
    send = pg.locator('.idea-questions [data-act="idea-q-send"]')
    assert send.inner_text() == "Send answers" and send.get_attribute("aria-disabled") == "true"
    pg.click('.idea-questions [data-act="idea-q-pick"][data-a="Yes"]')
    assert send.inner_text() == "Send answer"                                     # one of the two so far
    box.fill("3.3 V")
    assert send.inner_text() == "Send 2 answers" and send.get_attribute("aria-disabled") is None    # the written answer counts
    send.click()
    for _ in range(40):
        if got:
            break
        pg.wait_for_timeout(250)
    assert got and "Which supply voltage should the board use? 3.3 V" in got[0] and "Is USB power enough? Yes" in got[0]


# ------------------------------------------------------------------ N9 (F-LIM(a)): a README cannot be made; the reply and the control say so
def _ask_readme(server, monkeypatch, reply):
    import serve
    import project as pm
    pm.create("n9", title="n9")
    monkeypatch.setattr(serve.agent, "respond", lambda *a, **k: {"reply": reply, "actions": [], "steps": [], "provider": "fake", "seconds": 1, "usage": {}})
    from test_chat_turns import call
    code, _ = call(server, "POST", "/api/chat", "n9", {"text": "Make a README for JLC with the order notes"})
    assert code == 200
    import session
    return [r for r in session.load_chat("n9", session.current("n9", None)) if r["role"] == "agent"][-1]


def test_n9_the_reply_says_what_was_not_done_and_what_to_do_instead_once(server, home, monkeypatch):
    rec = _ask_readme(server, monkeypatch, "I cannot make a README here, the outputs have none.")
    t = rec["text"]
    assert t.count("The tool does not make a README") <= 1 and "order note" in t.lower()
    assert "Use the generated order note" in t                  # what can be done instead, in words
    assert t.count("Use the generated order note") == 1
    assert "Tracked on your Findings list" in t


def test_n9_the_outputs_page_shows_the_refusal_at_the_control(server, home, browser, monkeypatch):
    _ask_readme(server, monkeypatch, "I cannot make a README here, the outputs have none.")
    pg = _open(browser, server, "n9", page="outputs")
    # f8027498 (16/12): one calm notice line; the Findings list is the panel of its chip, in "N more" when it is not an open problem: open it
    pg.wait_for_selector(".lg-card", state="attached")
    if not pg.locator('.pv-status [data-act="pv-chip"][data-k="findings"]').is_visible():
        pg.click('.pv-status [data-k="more"]')
    pg.locator('[data-act="pv-chip"][data-k="findings"]:visible').first.click()
    pg.wait_for_selector(".lg-card")
    main = pg.evaluate("() => (document.querySelector('main') || document.body).innerText")
    line = [ln for ln in main.splitlines() if "cannot make a README" in ln]
    assert line, main[:1500]                                    # the refusal is on the page, not behind a closed Details
    assert any("order note" in ln.lower() for ln in main.splitlines())


# ------------------------------------------------------------------ N7 (W11(c)): the end-of-turn line names the sheet
def test_n7_the_end_of_turn_message_names_the_sheet_it_wrote(server, home, monkeypatch):
    import project as pm
    import serve
    import session
    pm.create("n7", title="n7")
    sheet = {"id": "Z42", "title": "Z42", "sections": [{"id": "A", "title": "A"}], "notes": [],
             "parts": [{"ref": "R91", "section": "A", "kind": "res", "pins": [{"num": "1", "name": "1", "net": "+3V3"}, {"num": "2", "name": "2", "net": "GND"}]}]}
    monkeypatch.setattr(serve.agent, "respond", lambda *a, **k: {"reply": "Done, I made the changes.", "actions": [{"type": "netlist.write", "sheet": "Z42", "data": sheet}],
                                                                 "steps": [], "provider": "fake", "seconds": 1, "usage": {}})
    from test_chat_turns import call
    assert call(server, "POST", "/api/chat", "n7", {"text": "Please write the new sheet."})[0] == 200
    rec = [r for r in session.load_chat("n7", session.current("n7", None)) if r["role"] == "agent"][-1]
    assert "wrote the netlist (sheet Z42)" in rec["text"], rec["text"]


# ------------------------------------------------------------------ N6 review: the server's own plain sentence is never replaced
def test_n6_a_plain_server_sentence_stays_visible_and_only_a_technical_text_is_mapped(tmp_path):
    from ux_node import run_ui
    script = r"""
    const cases = %s;
    console.log(JSON.stringify(cases.map(c => failureView(c, {title: 'The step failed'}))));
    """ % json.dumps([
        "library.IntLib is locked (WinError 32): Altium still has the library open or installed. Close the library project in Altium (or restart Altium) and build again.",
        "headless Edge did not start (is the profile in use?)",
        "Refused: C35 is already on line C100 and the card names no other ref.",
        "[Errno 111] Connection refused",
        "HTTPSConnectionPool(host='x.example', port=443): Read timed out. (read timeout=10)",
        "[WinError 32] The process cannot access the file because it is being used by another process: 'C:\\p\\x.IntLib'",
    ])
    v = run_ui(("js/kit.js", "js/core.js"), script, tmp_path)
    assert "Close the library project in Altium (or restart Altium) and build again." in v[0]["sentence"]
    assert "WinError" not in v[0]["sentence"] and "in use by another program" not in v[0]["sentence"]
    assert "is the profile in use?" in v[1]["sentence"] and "Close the program that holds it" not in v[1]["sentence"]
    assert v[2]["sentence"] == "Refused: C35 is already on line C100 and the card names no other ref." and v[2]["raw"] == v[2]["sentence"]
    assert "did not answer" in v[3]["sentence"] and "Errno" not in v[3]["sentence"]
    assert "too long" in v[4]["sentence"] and "HTTPSConnectionPool" not in v[4]["sentence"]
    assert "in use by another program" in v[5]["sentence"] and "WinError" not in v[5]["sentence"]
    assert "WinError 32" in v[0]["raw"]      # the raw text stays whole
