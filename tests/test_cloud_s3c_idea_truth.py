"""Cloud round 4/12, stream 3c: B1 (a part swap marks only what rests on that part), R3 (size label), B4 (card checks after the datasheet).
Real server over HTTP, real project files."""
import json
import threading
import urllib.request

import pytest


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


def _post(server, project, path, data=None):
    req = urllib.request.Request(f"{server}{path}?project={project}", data=json.dumps(data or {}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _get(server, project, path):
    with urllib.request.urlopen(f"{server}{path}{'&' if '?' in path else '?'}project={project}", timeout=20) as r:
        return json.loads(r.read())


def _it(topic, text, **kw):
    return {"topic": topic, "text": text, "by": "agent", "status": "confirmed", "assumed": False, "ts": 1, **kw}


# ------------------------------------------------------------------ B1
def test_b1_a_swap_marks_only_what_rests_on_the_part(server, empty):
    import store
    store.propose_bom(empty, "U2", {"mpn": "STM32L476RGT6", "value": "STM32L476RGT6", "refs": ["U2"], "role": "MCU"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    items = [_it("Power input", "Powered from a USB-C connector, 5 V in"),
             _it("Reset button", "A push button resets the board"),
             _it("Enclosure", "Fits a 40x30 mm board; can mount with M3 screws"),
             _it("Status LED", "One green LED, resistor sized for 2 mA current"),
             _it("DFU", "Flash over USB DFU via BOOT0 of the STM32L476RGT6"),
             _it("Boot", "The MCU boots from internal flash with no strap pins")]
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": items, "blocks": [], "links": [], "confirmed": True}))
    _post(server, empty, "/api/bom/propose", {"line": "U2", "changes": {"mpn": "STM32F411CEU6"}})
    pid = store.proposals(empty)[-1]["id"]
    _post(server, empty, "/api/proposal", {"id": pid, "decision": "approved"})
    got = {i["topic"]: i for i in store.load_idea_working(empty)["agreed"]}
    for t in ("Power input", "Reset button", "Enclosure", "Status LED"):
        assert got[t]["status"] == "confirmed" and not got[t].get("unverified_reason"), t
    assert got["DFU"]["status"] == "unverified" and "names STM32L476RGT6" in got["DFU"]["unverified_reason"]
    assert got["Boot"]["status"] == "unverified" and "MCU" in got["Boot"]["unverified_reason"]


# ------------------------------------------------------------------ R3
import os  # noqa: E402

CHROME = "/opt/pw-browsers/chromium"


@pytest.fixture
def browser():
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed: run `.venv/bin/pip install playwright==1.63.0` (Chromium is preinstalled; never `playwright install`)")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


def _row(topic="Board", text="The board is 30x20 mm", **kw):
    return {"topic": topic, "text": text, "by": "agent", "status": "confirmed", "assumed": False, "ts": "2026-12-04T10:00:00", **kw}


def _set(project, items=(), **top):
    import store
    idea = store.load_idea_working(project)
    idea["agreed"] = list(items)
    idea.update(top)
    store.save_idea_draft(project, idea)


# source -> (stored source, label the page shows). "from the idea text" only when the idea's own text states the size.
R3_ROWS = {
    "student-written goal":              (dict(goal="Sensor board, 30x20 mm board", goal_by="student", goal_status="confirmed"), "text", "from the idea text"),
    "confirmed requirement by the student": (dict(items=[_row(by="student")]), "text", "from the idea text"),
    "confirmed requirement by the agent":   (dict(items=[_row()]), "text", "from the idea text"),
    "goal the agent wrote":              (dict(goal="Sensor board, 30x20 mm board", goal_by="agent", goal_status="confirmed"), "agent_goal", "from the agent's description"),
    "goal the agent proposed":           (dict(goal="Sensor board, 30x20 mm board", goal_by="agent", goal_status="proposed"), "assumed", "Assumed"),
    "requirement the agent proposed":    (dict(items=[_row(status="proposed")]), "assumed", "Assumed"),
    "requirement marked assumed":        (dict(items=[_row(assumed=True)]), "assumed", "Assumed"),
}


@pytest.mark.parametrize("name", list(R3_ROWS))
def test_r3_the_size_label_says_where_the_size_comes_from(server, empty, name):
    top, src, _label = dict(R3_ROWS[name][0]), R3_ROWS[name][1], R3_ROWS[name][2]
    items = top.pop("items", [])
    _set(empty, items, **top)
    board = _get(server, empty, "/api/state")["idea"]["board"]
    assert (board["width_mm"], board["height_mm"], board["source"]) == (30.0, 20.0, src), name


def test_r3_an_agent_description_wins_nothing_over_the_students_own_text(server, empty):
    _set(empty, [_row(by="student", text="Board 50x40 mm")], goal="Sensor board, 30x20 mm board", goal_by="agent", goal_status="confirmed")
    board = _get(server, empty, "/api/state")["idea"]["board"]
    assert (board["width_mm"], board["height_mm"], board["source"]) == (50.0, 40.0, "text")


def test_r3_set_with_the_same_numbers_makes_the_size_the_students(server, empty):
    _set(empty, [], goal="Sensor board, 30x20 mm board", goal_by="agent", goal_status="confirmed")
    assert _get(server, empty, "/api/state")["idea"]["board"]["source"] == "agent_goal"
    _post(server, empty, "/api/idea/board", {"width": 30, "height": 20})
    assert "source" not in _get(server, empty, "/api/state")["idea"]["board"]


@pytest.mark.parametrize("w,h", [(1366, 768), (1024, 700)])
@pytest.mark.parametrize("name", list(R3_ROWS))
def test_r3_the_page_shows_that_label(server, empty, browser, name, w, h):
    top, label = dict(R3_ROWS[name][0]), R3_ROWS[name][2]
    items = top.pop("items", [])
    _set(empty, items, **top)
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project=empty")
    pg.wait_for_selector("#nav [data-nav]")
    pg.click('[data-nav="idea"]')
    pg.wait_for_selector(".board-size")
    txt = pg.inner_text(".board-size")
    assert label in txt, (name, txt)
    if label != "from the idea text":
        assert "from the idea text" not in txt, (name, txt)
    r = pg.evaluate("() => { const b = document.querySelector('.board-size').getBoundingClientRect(); return b.right <= innerWidth && b.left >= 0; }")
    assert r, "the board size row is cut at the page edge"


def test_r3_hebrew_description_reads_as_the_agents_and_is_not_clipped(server, empty, browser):
    _set(empty, [], goal="לוח חיישנים, לוח 30x20 מ\"מ", goal_by="agent", goal_status="confirmed")
    assert _get(server, empty, "/api/state")["idea"]["board"]["source"] == "agent_goal"
    pg = browser.new_page(viewport={"width": 1366, "height": 768})
    pg.goto(f"{server}/?project=empty")
    pg.wait_for_selector("#nav [data-nav]")
    pg.click('[data-nav="idea"]')
    pg.wait_for_selector(".board-size")
    assert "from the agent's description" in pg.inner_text(".board-size")
    r = pg.evaluate("""() => { const t = document.querySelector('.desc-text span[dir=auto]'); const b = t.getBoundingClientRect(); const p = t.closest('.view').getBoundingClientRect();
        return {dir: t.getAttribute('dir'), in: b.left >= p.left - 1 && b.right <= p.right + 1}; }""")
    assert r == {"dir": "auto", "in": True}, r


# ------------------------------------------------------------------ B4
def _ldo_card(project):
    import store
    (store.pdir(project) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": [{"topic": "Env", "text": "Ambient temperature up to 40 C", "by": "student", "status": "confirmed"}],
                                                               "blocks": [], "links": [], "confirmed": True}))
    store.propose_bom(project, "U5", {"mpn": "SYN-LDO", "value": "3.3 V LDO", "refs": ["U5"], "role": "3.3 V LDO from 5 V, load 400 mA", "datasheet": "SYN-LDO.pdf"},
                      reason="3.3 V LDO from 5 V, load 400 mA", new=True)


def _checks(server, project):
    return [p.get("checks") for p in _get(server, project, "/api/state")["proposals"] if p["status"] == "pending"][0]


def _datasheet(project, theta):
    import store
    d = store.pdir(project) / "sources"
    d.mkdir(exist_ok=True)
    (d / "SYN-LDO.txt").write_text(f"SYN-LDO low dropout regulator\nThermal resistance junction-to-ambient RthJA {theta} C/W\nTJ max 125 C\n")


def test_b4_a_check_that_said_not_checked_runs_again_when_the_datasheet_arrives(server, empty):
    _ldo_card(empty)
    first = _checks(server, empty)
    assert first["not_determined"] and "thetaJA" in first["not_determined"][0] and not first["flags"]
    _datasheet(empty, 400)                                    # the datasheet arrives: the same waiting card now has the number
    ck = _checks(server, empty)
    assert not ck["not_determined"] and "Tj 312 C exceeds" in ck["flags"][0], ck
    _datasheet(empty, 40)                                     # a better part sheet: the same card now passes
    ck = _checks(server, empty)
    assert ck["checked"] == ["regulator thermal"] and not ck["flags"] and not ck["not_determined"], ck


def test_b4_a_decided_card_keeps_the_checks_it_had(server, empty):
    import store
    _ldo_card(empty)
    pid = store.proposals(empty)[-1]["id"]
    store.decide(empty, pid, "approved")
    _datasheet(empty, 400)
    row = next(p for p in _get(server, empty, "/api/state")["proposals"] if p["id"] == pid)
    assert row["status"] == "approved" and row["checks"]["not_determined"], row


def test_r3_once_the_student_confirms_the_idea_its_description_is_the_idea_text(server, empty):
    import store
    store.set_idea_goal(empty, "Sensor board, 30x20 mm board", by="agent")
    assert _get(server, empty, "/api/state")["idea"]["board"]["source"] in ("agent_goal", "assumed")      # in the draft, proposed (T03), not yet the student's
    store.confirm_idea(empty)
    assert _get(server, empty, "/api/state")["idea"]["board"]["source"] == "text"


def test_b1_a_cite_to_the_old_part_marks_it_and_a_cite_to_another_document_does_not(server, empty):
    import store
    d = store.pdir(empty) / "sources"
    d.mkdir(exist_ok=True)
    (d / "STM32L476RGT6.txt").write_text("cover\fStartup time is under 2 ms\f")
    (d / "JLC-capabilities.txt").write_text("x\fBOOT0 strap resistor 10k allowed\f")
    store.propose_bom(empty, "U2", {"mpn": "STM32L476RGT6", "value": "STM32L476RGT6", "refs": ["U2"], "role": "MCU", "datasheet": "STM32L476RGT6.pdf"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    items = [_it("Startup", "Starts in under 2 ms", cites=[{"file": "STM32L476RGT6", "page": 2, "quote": "Startup time is under 2 ms"}]),
             _it("Strap", "Use a BOOT0 strap resistor", cites=[{"file": "JLC-capabilities", "page": 2, "quote": "BOOT0 strap resistor 10k"}])]
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": items, "blocks": [], "links": [], "confirmed": True}))
    _post(server, empty, "/api/bom/propose", {"line": "U2", "changes": {"mpn": "STM32F411CEU6"}})
    _post(server, empty, "/api/proposal", {"id": store.proposals(empty)[-1]["id"], "decision": "approved"})
    got = {i["topic"]: i for i in store.load_idea_working(empty)["agreed"]}
    assert got["Startup"]["status"] == "unverified" and "its source is the datasheet of STM32L476RGT6" in got["Startup"]["unverified_reason"]
    assert got["Strap"]["status"] == "confirmed"


def test_b4_nothing_changed_means_the_checks_are_not_run_again(server, empty, monkeypatch):
    import part_checks
    _ldo_card(empty)
    calls = []
    real = part_checks.check_card
    monkeypatch.setattr(part_checks, "check_card", lambda *a, **k: calls.append(1) or real(*a, **k))
    for _ in range(4):                                         # four state polls
        _checks(server, empty)
    assert len(calls) == 1, calls
    _datasheet(empty, 400)                                     # the datasheet arrives: one more run, and the card changes
    assert "exceeds" in _checks(server, empty)["flags"][0]
    for _ in range(3):
        _checks(server, empty)
    assert len(calls) == 2, calls


def test_b4_a_check_that_raises_leaves_the_card_and_logs_once(server, empty, monkeypatch):
    import part_checks
    import runlog
    _ldo_card(empty)
    first = _checks(server, empty)
    logged = []
    monkeypatch.setattr(runlog, "exception", lambda kind, exc=None, **f: logged.append((kind, str(exc), f)))

    def boom(*a, **k):
        raise RuntimeError("datasheet reader broke")
    monkeypatch.setattr(part_checks, "check_card", boom)
    _datasheet(empty, 400)                                     # an input changed, so the check is tried
    for _ in range(3):
        assert _checks(server, empty) == first                 # the card stays as it was
    assert len(logged) == 1 and logged[0][0] == "card_checks_failed" and "datasheet reader broke" in logged[0][1], logged
