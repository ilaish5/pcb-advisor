"""Cloud round 4/12, stream 4b2: W2, R5, B12, R9, O5. Real server, real project, real Chromium (skipped where there is none)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
CHROME = "/opt/pw-browsers/chromium"
VIEWPORTS = [(1366, 768), (1024, 700)]
HEBREW = "דרישה בעברית: הלוח חייב לעבוד מ-5V בלבד"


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
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed: run `.venv/bin/pip install playwright` (Chromium is preinstalled at /opt/pw-browsers/chromium; do not run `playwright install`)")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME + ": set it up as in docs/cloud-2026-12-04/BRIEF.md (Chromium is preinstalled in the cloud container)")
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


def _post(server, project, path, data=None):
    req = urllib.request.Request(f"{server}{path}?project={project}", data=json.dumps(data or {}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _state(server, project):
    with urllib.request.urlopen(f"{server}/api/state?project={project}", timeout=20) as r:
        return json.loads(r.read())


def _idea(project, items, goal="", constraints=None, goal_status=None):
    import store
    idea = store.load_idea_working(project)
    idea["agreed"] = [dict({"by": "agent", "ts": "2026-12-04T10:00:00"}, **i) for i in items]
    idea["goal"] = goal
    if goal_status:
        idea["goal_status"] = goal_status
    if constraints:
        idea["constraints"] = {"items": constraints}
    store.save_idea_draft(project, idea)


def _open(browser, server, project, w, h, page="idea"):
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project={project}")
    pg.wait_for_selector("#nav [data-nav]")
    pg.click(f'[data-nav="{page}"]')
    return pg


# ------------------------------------------------------------------ W2
@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_w2_every_requirement_and_the_bulk_buttons_are_reachable(server, empty, browser, w, h):
    """W2: 9 requirements, the list box is shorter than its content. Each row's Accept is reachable by scrolling the list, the bulk buttons stay
    in view while it scrolls, and the box says there is more (a bar that is always drawn, and a shadow at the cut edge)."""
    items = [{"topic": f"T{i}", "text": f"requirement {i}", "status": "proposed" if i % 2 else "confirmed", "by": "agent"} for i in range(9)]
    items[2]["text"] = HEBREW
    _idea(empty, items)
    pg = _open(browser, server, "empty", w, h)
    pg.wait_for_selector(".req-row")
    assert pg.locator(".req-row").count() == 9
    box = pg.evaluate("""() => { const s = document.querySelector('.req-scroll'), c = getComputedStyle(s);
        return {client: s.clientHeight, scroll: s.scrollHeight, bar: c.scrollbarWidth, bg: c.backgroundImage}; }""")
    assert box["scroll"] > box["client"], "the repro needs a list longer than its box"
    assert box["bar"] == "auto" and box["bg"].count("linear-gradient") >= 4, box           # the cue that the list scrolls
    seen = set()
    for i in range(9):
        row = pg.locator(".req-row").nth(i)
        row.scroll_into_view_if_needed()
        # F3 (3562de5e): the bulk buttons live in the fixed dock under the list, so they are on screen and uncovered whatever the list's scroll
        r = pg.evaluate("""(i) => { const row = document.querySelectorAll('.req-row')[i], s = document.querySelector('.req-scroll').getBoundingClientRect(), b = row.getBoundingClientRect();
            const el = document.querySelector('.idea-dock .req-bulk'), bulk = el.getBoundingClientRect(), hit = document.elementFromPoint(bulk.left + 4, bulk.top + bulk.height / 2);
            return {inside: b.top >= s.top - 1 && b.bottom <= s.bottom + 1, bulkIn: bulk.top >= 0 && bulk.bottom <= innerHeight && bulk.top >= s.bottom - 1 && !!hit && el.contains(hit)}; }""", i)
        assert r["inside"], f"row {i} cannot be brought into view"
        assert r["bulkIn"], f"Accept all / Dismiss all scrolled away at row {i}"
        seen.add(i)
    assert len(seen) == 9
    hdr = pg.inner_text(".vh .meta")
    assert "9 requirements" in hdr
    # Hebrew: the line sets its own direction and is not clipped sideways
    r = pg.evaluate("""() => { const t = [...document.querySelectorAll('.req-text')].find(e => /[\\u0590-\\u05FF]/.test(e.textContent)), c = getComputedStyle(t.closest('.req-line'));
        const l = t.closest('.req-row').getBoundingClientRect(); const b = t.getBoundingClientRect(); return {dir: t.getAttribute('dir'), right: b.right <= l.right + 1, left: b.left >= l.left - 1}; }""")
    assert r == {"dir": "auto", "right": True, "left": True}, r


def _many(n):
    return [{"topic": f"T{i}", "text": f"requirement {i} " + "word " * 12, "status": "proposed"} for i in range(n)]


@pytest.mark.parametrize("n", [9, 20])
@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_w2_show_all_is_one_click_and_second_click_restores(server, empty, browser, w, h, n):
    _idea(empty, _many(n))
    pg = _open(browser, server, "empty", w, h)
    pg.wait_for_selector(".req-row")
    btn = pg.locator('[data-act="idea-expand"]')
    assert btn.is_visible() and btn.inner_text().strip() == f"Show all {n}"
    short = pg.evaluate("() => { const s = document.querySelector('.req-scroll'); return [s.clientHeight, s.scrollHeight]; }")
    assert short[1] > short[0]
    btn.click()
    assert pg.locator('[data-act="idea-expand"]').inner_text().strip() == "Show less"
    full = pg.evaluate("() => { const s = document.querySelector('.req-scroll'); return [s.clientHeight, s.scrollHeight]; }")
    assert full[0] >= full[1] - 1, f"the box still cuts the list: {full}"
    for i in range(n):                      # every row and its two buttons can be brought on screen by scrolling the page
        r = pg.evaluate("""(i) => { const row = document.querySelectorAll('.req-row')[i]; row.scrollIntoView({block: 'center'});
            const v = document.querySelector('.view').getBoundingClientRect(), b = row.getBoundingClientRect(), a = row.querySelector('[data-act="confirm-req"]').getBoundingClientRect();
            return {row: b.top >= v.top - 1 && b.bottom <= v.bottom + 1, acc: a.top >= v.top && a.bottom <= v.bottom}; }""", i)
        assert r["row"] and r["acc"], (i, r)
    pg.locator('[data-act="idea-expand"]').click()
    assert pg.locator('[data-act="idea-expand"]').inner_text().strip() == f"Show all {n}"
    back = pg.evaluate("() => { const s = document.querySelector('.req-scroll'); return [s.clientHeight, s.scrollHeight]; }")
    assert back[1] > back[0] and abs(back[0] - short[0]) <= 2, (back, short)


def test_w2_expanded_state_is_remembered_for_the_project(server, empty, browser):
    _idea(empty, _many(9))
    pg = _open(browser, server, "empty", 1366, 768)
    pg.wait_for_selector(".req-row")
    pg.click('[data-act="idea-expand"]')
    pg.click('[data-nav="outputs"]')
    pg.click('[data-nav="idea"]')
    pg.wait_for_selector(".req-row")
    assert pg.locator('[data-act="idea-expand"]').inner_text().strip() == "Show less"


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_w2_keyboard_focus_is_never_hidden_under_the_pinned_bar(server, empty, browser, w, h):
    """Review: 20 rows, Shift+Tab from the last row; the focused control must be the topmost element at its centre."""
    _idea(empty, _many(20))
    pg = _open(browser, server, "empty", w, h)
    pg.wait_for_selector(".req-row")
    pg.locator(".req-row").nth(19).locator('[data-act="delete-req"]').focus()
    covered = []
    for step in range(45):
        pg.keyboard.press("Shift+Tab")
        r = pg.evaluate("""() => { const a = document.activeElement; if (!a || !a.closest('.req-scroll')) return null; const b = a.getBoundingClientRect();
            const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return {ok: !!top && (top === a || a.contains(top)), tag: a.dataset.act || a.className}; }""")
        if r and not r["ok"]:
            covered.append((step, r["tag"]))
    assert not covered, covered


# ------------------------------------------------------------------ R5
def _btn_text(pg, act):
    loc = pg.locator(f'.req-bulk [data-act="{act}"]')
    return loc.inner_text().strip() if loc.count() else None


def _setup_r5(empty):
    cons = [{"id": "mh1", "kind": "mounting_hole", "by": "agent", "status": "proposed", "diameter_mm": 3.2, "inset_mm": 4, "corners": ["TL"]}]
    _idea(empty, [
        {"topic": "A", "text": "one", "status": "proposed"},
        {"topic": "B", "text": "two", "status": "proposed"},
        {"topic": "C", "text": "three (assumed)", "status": "proposed"},
        {"topic": "U", "text": "check me", "status": "unverified", "unverified_reason": "part changed"},
        {"topic": "K", "text": "kept", "status": "confirmed"},
    ], goal="A 5 V board", goal_status="proposed", constraints=cons)


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_r5_the_counts_are_what_each_button_does(server, empty, browser, w, h):
    """R5: Accept all counts proposed items + proposed description + unconfirmed constraints (not the unverified one); Dismiss all counts proposed
    items + the proposed description. Each count is compared with what the click really changed on the server."""
    _setup_r5(empty)
    pg = _open(browser, server, "empty", w, h)
    pg.wait_for_selector(".req-bulk")
    accept_label, dismiss_label = _btn_text(pg, "accept-all"), _btn_text(pg, "dismiss-all")
    assert accept_label == "Accept all (5)" and dismiss_label == "Dismiss all (4)", (accept_label, dismiss_label)    # Accept: 3 proposed + description + 1 constraint; Dismiss: 3 proposed + description
    before = _state(server, "empty")["idea"]
    assert sum(1 for i in before["agreed"] if i["status"] == "proposed") == 3
    assert [c["status"] for c in before["constraints"]["items"]] == ["proposed"]
    pg.click('.req-bulk [data-act="accept-all"]')
    pg.wait_for_function("() => !document.querySelector('.req-bulk [data-act=\"accept-all\"]')")
    after = _state(server, "empty")["idea"]
    changed = sum(1 for i in after["agreed"] if i["status"] == "confirmed") - 1 + (after["goal_status"] == "confirmed") + sum(c["status"] == "confirmed" for c in after["constraints"]["items"])
    assert changed == 5, changed         # 3 items + description + constraint = the 5 in the label
    assert [i["status"] for i in after["agreed"] if i["topic"] == "U"] == ["unverified"]        # untouched, and still counted nowhere in the bulk buttons


def test_r5_dismiss_acts_only_on_what_its_count_says(server, empty, browser):
    _setup_r5(empty)
    pg = _open(browser, server, "empty", 1366, 768)
    pg.wait_for_selector(".req-bulk")
    n = int(_btn_text(pg, "dismiss-all").split("(")[1].rstrip(")"))
    before = _state(server, "empty")["idea"]
    pg.click('.req-bulk [data-act="dismiss-all"]')
    pg.wait_for_function("() => !document.querySelector('.req-bulk [data-act=\"dismiss-all\"]')")
    after = _state(server, "empty")["idea"]
    removed = len(before["agreed"]) - len(after["agreed"]) + (1 if before["goal"] and not after["goal"] else 0)
    assert removed == n == 4
    assert len(after["constraints"]["items"]) == 1          # the constraint is not dismissed by this button, so it is not in its count
    assert any(i["status"] == "unverified" for i in after["agreed"])


def test_r5_only_unverified_items_means_no_bulk_buttons(server, empty, browser):
    _idea(empty, [{"topic": "U", "text": "check me", "status": "unverified"}])
    pg = _open(browser, server, "empty", 1366, 768)
    pg.wait_for_selector(".req-row")
    assert pg.locator(".req-bulk").count() == 0
    # the next step is the header's Now (09365cb, 389c23b: one next step), no separate line: it asks for no Accept, and the header's
    # "1 unverified" says what to do (Still true on the row)
    nxt = pg.inner_text(".vh-now")
    assert "accept" not in nxt.lower(), nxt
    unv = pg.locator(".vh .meta .warn-t")
    assert "1 unverified" in unv.inner_text() and "Still true" in unv.get_attribute("title")
    assert pg.locator('.req-row [data-act="confirm-req"]').inner_text().strip() == "Still true"


def test_r5_every_number_about_proposals_on_the_page_is_the_same(server, empty, browser):
    """Review: header 'N proposed', the button, the Next line and the draft bar all speak of the same N; unverified items have their own words."""
    import re
    _setup_r5(empty)
    pg = _open(browser, server, "empty", 1366, 768)
    pg.wait_for_selector(".req-bulk")
    n = int(re.search(r"\((\d+)\)", _btn_text(pg, "accept-all")).group(1))
    header = pg.inner_text(".vh .meta")
    nxt = pg.inner_text(".vh-now-t")             # the next step is the header's Now (09365cb, 389c23b), not a line of its own
    bar = pg.inner_text(".idea-draft") if pg.locator(".idea-draft").count() else ""
    assert f"{n} proposed" in header and "1 unverified" in header, header
    assert f"{n} idea proposals waiting" in nxt, nxt
    if bar:
        assert f"{n} proposals to accept" in bar, bar
    nums = {int(x) for x in re.findall(r"(\d+) proposed|(\d+) idea proposals|(\d+) proposals", header + "\n" + nxt + "\n" + bar) for x in x if x}
    assert nums == {n}, nums


def test_r5_after_dismiss_all_the_constraint_button_says_what_it_does(server, empty, browser):
    _setup_r5(empty)
    pg = _open(browser, server, "empty", 1366, 768)
    pg.wait_for_selector(".req-bulk")
    pg.click('.req-bulk [data-act="dismiss-all"]')
    pg.wait_for_function("() => !document.querySelector('.req-bulk [data-act=\"dismiss-all\"]')")
    assert _btn_text(pg, "accept-all") == "Accept all (1)"


# ------------------------------------------------------------------ B12
def _bom_log(project, events):
    import store
    p = store.pdir(project) / "bom-log.jsonl"
    with p.open("a", encoding="utf-8") as f:
        for n, (line, mpn, before) in enumerate(events):
            f.write(json.dumps({"ts": f"2026-12-0{n + 1}T10:00:00", "by": "agent-approved", "line": line, "changes": {"refs": [line], "value": "x", "mpn": mpn},
                                "before": {"mpn": before}, "reason": "t", "sources": [], "proposal": f"p{n}"}) + "\n")


def test_b12_a_replacement_the_records_hold_is_named(empty):
    import idea_stale
    _bom_log(empty, [("U9", "ME6211C33M5G-N", None), ("U9", "AP2112K-3.3TRG1", "ME6211C33M5G-N")])
    _idea(empty, [], goal="An LDO: ME6211C33M5G-N on the rail.")
    m = [x for x in idea_stale.marks(empty) if x["kind"] == "part"]
    assert m and m[0]["replaced_by"] == "AP2112K-3.3TRG1" and "AP2112K-3.3TRG1" in m[0]["now"], m


def test_b12_no_record_no_name(empty):
    import idea_stale
    _bom_log(empty, [("U9", "ME6211C33M5G-N", None), ("U9", "", "ME6211C33M5G-N")])      # removed, nothing replaced it
    _idea(empty, [], goal="An LDO: ME6211C33M5G-N on the rail.")
    m = [x for x in idea_stale.marks(empty) if x["kind"] == "part"]
    assert m and "replaced_by" not in m[0] and m[0]["now"] == "no longer in the BOM", m


def test_b12_chain_ends_in_a_part_the_bom_holds(empty):
    import idea_stale
    _bom_log(empty, [("U9", "AAAA1111X", None), ("U9", "BBBB2222X", "AAAA1111X"), ("U9", "CCCC3333X", "BBBB2222X")])
    _idea(empty, [], goal="Uses AAAA1111X.")
    assert [x["replaced_by"] for x in idea_stale.marks(empty) if x["kind"] == "part"] == ["CCCC3333X"]


def test_b12_another_line_swapping_the_same_part_does_not_rename_it(empty):
    """Review: U1 swapped A to B; later U2 swapped B to C while U1 still holds B. A text naming A must be told B, never C."""
    import idea_stale
    _bom_log(empty, [("U1", "AAAA1111X", None), ("U2", "BBBB2222X", None), ("U1", "BBBB2222X", "AAAA1111X"), ("U2", "CCCC3333X", "BBBB2222X")])
    _idea(empty, [], goal="Uses AAAA1111X.")
    assert [x["replaced_by"] for x in idea_stale.marks(empty) if x["kind"] == "part"] == ["BBBB2222X"]


def test_b12_two_lines_replaced_the_part_differently_names_nothing(empty):
    import idea_stale
    _bom_log(empty, [("R1", "AAAA1111X", None), ("R2", "AAAA1111X", None), ("R1", "BBBB2222X", "AAAA1111X"), ("R2", "CCCC3333X", "AAAA1111X")])
    _idea(empty, [], goal="Uses AAAA1111X.")
    m = [x for x in idea_stale.marks(empty) if x["kind"] == "part"]
    assert m and "replaced_by" not in m[0] and m[0]["now"] == "no longer in the BOM", m


def test_b12_use_x_keeps_a_proposed_description_proposed(server, empty):
    """Review: the part-name fix posts through the real route and must not accept the agent's proposed description."""
    _bom_log(empty, [("U9", "ME6211C33M5G-N", None), ("U9", "AP2112K-3.3TRG1", "ME6211C33M5G-N")])
    _idea(empty, [{"topic": "A", "text": "x", "status": "confirmed"}], goal="An LDO: ME6211C33M5G-N.", goal_status="proposed")
    st = _post(server, "empty", "/api/idea/goal", {"text": "An LDO: AP2112K-3.3TRG1.", "keep_status": True})
    assert st["idea"]["goal"] == "An LDO: AP2112K-3.3TRG1." and st["idea"]["goal_status"] == "proposed"
    st = _post(server, "empty", "/api/idea/goal", {"text": "typed by the student"})          # an ordinary edit still confirms
    assert st["idea"]["goal_status"] == "confirmed"


def test_b12_button_rewrites_the_description_in_the_browser(server, empty, browser):
    _bom_log(empty, [("U9", "ME6211C33M5G-N", None), ("U9", "AP2112K-3.3TRG1", "ME6211C33M5G-N")])
    _idea(empty, [{"topic": "A", "text": "x", "status": "confirmed"}], goal="An LDO: ME6211C33M5G-N on the rail. שלום")
    pg = _open(browser, server, "empty", 1366, 768)
    pg.click('[data-act="pv-chip"][data-k="idea:stale"]')       # the out-of-date texts are a chip of the notice area; its panel holds the fix
    pg.wait_for_selector('[data-act="stale-fix"]')
    assert "replaced by AP2112K-3.3TRG1" in pg.inner_text(".desc-stale")
    pg.click('[data-act="stale-fix"]')
    pg.wait_for_function("() => !document.querySelector('[data-act=\"stale-fix\"]')")
    goal = _state(server, "empty")["idea"]["goal"]
    assert goal == "An LDO: AP2112K-3.3TRG1 on the rail. שלום", goal


def test_b12_button_in_the_browser_keeps_a_proposed_description_proposed(server, empty, browser):
    _bom_log(empty, [("U9", "ME6211C33M5G-N", None), ("U9", "AP2112K-3.3TRG1", "ME6211C33M5G-N")])
    _idea(empty, [{"topic": "A", "text": "x", "status": "confirmed"}], goal="An LDO: ME6211C33M5G-N.", goal_status="proposed")
    pg = _open(browser, server, "empty", 1366, 768)
    pg.click('[data-act="pv-chip"][data-k="idea:stale"]')       # the fix is in the out-of-date chip's panel
    pg.wait_for_selector('[data-act="stale-fix"]')
    pg.click('[data-act="stale-fix"]')
    pg.wait_for_function("() => !document.querySelector('[data-act=\"stale-fix\"]')")
    idea = _state(server, "empty")["idea"]
    assert idea["goal"] == "An LDO: AP2112K-3.3TRG1." and idea["goal_status"] == "proposed"
    assert pg.locator('.desc-block [data-act="confirm-desc"]').count() == 1          # still waiting for the student's Accept


def test_b12_staleFixText_is_exact():
    src = (ROOT / "ui/js/views/idea.js").read_text(encoding="utf-8")
    a = src.index("function staleFixText")
    code = src[a:src.index("\n}\n", a) + 3] + "\nconsole.log(JSON.stringify([staleFixText('ME6211 or ME6211C33, not XME6211', 'ME6211', 'NEW1'), staleFixText('a.b', '.', 'x')]));"
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
    assert json.loads(out.stdout) == ["NEW1 or ME6211C33, not XME6211", "a.b"], out.stderr + out.stdout


# ------------------------------------------------------------------ R9
def test_r9_a_link_made_elsewhere_lights_the_button(server, empty, browser):
    prj = ROOT / "tests/fixtures/altium/project/WCTopping.PrjPcb"
    pg = browser.new_page(viewport={"width": 1366, "height": 768})
    pg.goto(f"{server}/?project=empty")
    pg.wait_for_selector(".prj-open.off")
    _post(server, "empty", "/api/altium/link", {"path": str(prj)})          # the agent (or another window) links the project; this page is not told
    pg.wait_for_selector(".prj-open:not(.off)", timeout=12000)
    assert pg.get_attribute(".prj-open", "data-act") == "open-altium"
    assert pg.get_attribute(".prj-open", "aria-disabled") == "false"
    _post(server, "empty", "/api/altium/unlink")
    pg.wait_for_selector(".prj-open.off", timeout=12000)                   # and it goes grey again when the link is removed elsewhere


# ------------------------------------------------------------------ O5
def _outputs_project(home, name="demo", files=10):
    """The led-chaser test project (13 unverified parts: the pin warning and the 'Before you order' card the page draws) with a linked Altium project and exports."""
    import store
    shutil.copytree(ROOT / "tests" / "fixtures" / "led-chaser", home / "projects" / name)
    exp = store.pdir(name) / "exports"
    exp.mkdir(exist_ok=True)
    for i in range(files):
        (exp / f"file{i}.csv").write_text("a,b\n" * 50)
    return name, exp


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_o5_every_file_row_is_on_screen_under_the_advice_cards(server, home, browser, w, h, altium_up):
    """On the Windows PC with Altium open (altium_up: off Windows the page gates every Altium button with its own notice). With the pin warning and the advice card on the page, the files table starts in the top 30% of the page (on the base it started at 47%, behind ~250 px of cards)."""
    name, exp = _outputs_project(home)
    _post(server, name, "/api/altium/link", {"path": str(ROOT / "tests/fixtures/altium/project/WCTopping.PrjPcb")})
    pg = _open(browser, server, name, w, h, page="outputs")
    pg.wait_for_selector(".out-tbl")
    assert pg.locator("text=Before you order").count() >= 1                      # the cards are there, the table still comes first
    top = pg.evaluate("() => document.querySelector('.out-tbl').getBoundingClientRect().top")
    assert top <= 0.3 * h, f"the files table starts at {top}px of a {h}px viewport (behind the advice cards); it must start in the top 30%"
    rows = pg.evaluate("() => document.querySelectorAll('.out-tbl tbody tr').length")
    assert rows == 10
    assert pg.evaluate("() => document.querySelector('.view').scrollWidth <= document.querySelector('.view').clientWidth")


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_o5_the_header_names_the_exports_folder_without_the_user_path(server, home, browser, w, h):
    # changed on purpose (Windows run 11/12, docs/e2e-2026-12-08/WIN-RUN-1211.md "F-outputs Path"): the header says "in exports/", never the
    # full folder path with the user's own folder in it; it fits on one line and the page never scrolls sideways
    name, exp = _outputs_project(home, files=3)
    pg = _open(browser, server, name, w, h, page="outputs")
    pg.wait_for_selector(".out-tbl")
    meta = pg.inner_text(".vh .meta")
    assert "3 files" in meta and "in exports/" in meta and str(exp.parent) not in meta, meta
    r = pg.evaluate("""() => { const span = [...document.querySelectorAll('.vh .meta span')].find(s => s.textContent.trim() === 'in exports/');
        const range = document.createRange(); range.selectNodeContents(span);
        return {lines: new Set([...range.getClientRects()].map(r => Math.round(r.top))).size, title: span.title || span.getAttribute('title') || ''}; }""")
    assert r["lines"] == 1 and "exports folder" in r["title"], r
    assert pg.evaluate("() => document.querySelector('.view').scrollWidth <= document.querySelector('.view').clientWidth")
