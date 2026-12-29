"""
Stream 4b1 (cloud round 4/12): the BOM page. W3 (the primary button), B13 (Not built yet), B14 (empty BOM), B15 (unreadable
datasheet, stored PDF link), R7 (the stock check after an approval), O4 (a check the network refuses says so).

UI parts run the whole files (kit, core, shell, pages, bom) in node, the way the browser loads them. W3 also runs the page in
real Chromium against a real server on real projects (skipped where Chromium is not installed).
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import store
from test_server import get, post, server  # noqa: F401  (the server fixture)

NODE = shutil.which("node")
FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/views/pages.js", "js/views/bom.js")


def node(body):
    if not NODE:
        pytest.skip("node is not installed")
    from ui_whole import ui_source
    # shell.js watches the DOM with a MutationObserver: the permissive stub has none, so give it a do-nothing one before the files load
    from ui_whole import HERE
    stub = (HERE / "ui_stub.js").read_text(encoding="utf-8")
    src = ui_source(*FILES).replace(stub, stub + "\nglobalThis.MutationObserver = class { observe() {} disconnect() {} }; globalThis.requestAnimationFrame = f => 0; globalThis.matchMedia = () => ({matches: false, addEventListener() {}, addListener() {}});\n", 1) + "\n" + body
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(src)
    try:
        r = subprocess.run([NODE, fh.name], capture_output=True, text=True)
    finally:
        os.unlink(fh.name)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


# ---------------------------------------------------------------- B13

def test_b13_a_line_nobody_built_yet_is_not_a_red_missing():
    out = node("""
      const l = {key: 'X1', refs: ['R1'], library: 'missing', pins_status: 'not_applicable', mpn: 'ABC123'};
      S = {library: [{line: 'X1', status: 'missing', build_status: '', built: false}], bom: [l]};
      const before = bomStatus(l);
      // a build ran and made no model for this line: that one IS a red Missing   // A13 (P08): it has a part number; one with none reads 'No part number' instead (next test)
      S.library = [{line: 'X1', status: 'missing', build_status: 'missing', built: false}];
      const ran = bomStatus(l);
      // no library row at all, the line is still 'missing'
      S.library = [];
      const norow = bomStatus(l);
      console.log(JSON.stringify([before, ran, norow]));""")
    before, ran, norow = json.loads(out)
    assert before["text"] == "Not built yet" and before["tone"] == "" and "Build library" in before["say"]
    assert norow["text"] == "Not built yet" and norow["tone"] == ""
    assert ran["text"] == "Missing" and ran["tone"] == "bad"


def test_a13_a_red_missing_line_with_no_part_number_says_so_and_offers_the_search():
    out = node("""
      const row = [{line: 'X1', status: 'missing', build_status: 'missing', built: false}];
      const bare = {key: 'X1', refs: ['R1'], library: 'missing', pins_status: 'not_applicable', mpn: ' ', lcsc: '', code: ''};
      const withpn = Object.assign({}, bare, {mpn: 'ABC123'});
      S = {library: row, bom: [bare]};
      const a = bomStatus(bare), b = bomStatus(withpn), c = bomStatus(Object.assign({}, bare, {lcsc: 'C25804'}));
      console.log(JSON.stringify([a, b, c]));""")
    a, b, c = json.loads(out)
    assert a["text"] == "No part number" and a["tone"] == "bad" and "search JLC" in a["say"]
    assert b["text"] == "Missing" and b["say"] == "The library build made no model for this part." and c == b


# ---------------------------------------------------------------- B14 + W3 (the strings the page draws)

BOMPAGE = """
  const html = (idea, pend, linked) => {
    S = {totals: {lines: 0}, bom: [], library: [], idea: {confirmed: idea}, proposals: pend ? [{id: 'p1', status: 'pending', kind: 'bom', line: 'X1', changes: {}}] : [], stages: []};
    impInfo = linked ? {linked: true, candidates: []} : null; impFor = PROJECT;
    return bomHTML(null);
  };
"""


def test_b14_an_empty_bom_after_the_idea_is_confirmed_offers_the_one_next_action():
    out = node(BOMPAGE + """
      const a = html(true, false, false), b = html(false, false, false);
      console.log(JSON.stringify([a, b]));""")
    confirmed, open_idea = json.loads(out)
    assert confirmed.count('data-act="bom-propose-parts"') == 1 and "btn pri" in confirmed.split('data-act="bom-propose-parts"')[0].rsplit("<button", 1)[1]
    assert "No parts yet" in confirmed
    assert "bom-propose-parts" not in open_idea and "before or after" in open_idea and "Confirm the idea first" not in open_idea


def test_b14_the_button_sends_one_generated_turn_to_the_agent():
    out = node("""
      const sent = [];
      showChat = () => {}; setView = () => {}; send = (t, o) => { sent.push([t, o]); };
      (async () => { await ACTIONS['bom-propose-parts'](); console.log(JSON.stringify(sent)); })();""")
    sent = json.loads(out)
    assert len(sent) == 1 and "Propose the parts" in sent[0][0] and sent[0][1]["generated"] is True and sent[0][1]["ctx"] is None


# ---------------------------------------------------------------- R7 + O4 (the check)

def _check_harness(answer):
    return f"""
      const calls = [], toasts = [];
      api = async (path, body) => {{ calls.push([path, body]); return {answer}; }};
      setState = () => {{}}; render = () => {{}}; renderCenter = () => {{}}; toast = m => toasts.push(m);
    """


def test_r7_after_an_approval_only_the_new_line_is_checked_not_the_whole_bom():
    out = node(_check_harness("{state: {}, result: {results: [{line: 'X3', supplier: 'LCSC', stock: 5}]}}") + """
      const old = {key: 'X1', refs: ['R1'], mpn: 'A1', supply: {LCSC: {stock: 9}}};          // already checked
      const fresh = {key: 'X3', refs: ['R3'], mpn: 'A3', supply: null};                      // the line the approval just made
      const none = {key: 'X4', refs: ['R4'], mpn: '', supply: null};                          // nothing to look up
      S = {bom: [old, fresh, none]};
      (async () => { bomAutoCheckAfterApproval(); await new Promise(r => setTimeout(r, 20));
        S = {bom: [old]}; bomAutoCheckAfterApproval(); await new Promise(r => setTimeout(r, 20));
        console.log(JSON.stringify(calls)); })();""")
    calls = json.loads(out)
    assert calls == [["/api/skill", {"name": "check", "args": ["X3"]}]]       # one call, one line; nothing when every line has an answer


def test_r7_the_header_button_still_checks_the_whole_bom():
    out = node(_check_harness("{state: {}, result: {results: []}}") + """
      S = {bom: []};
      (async () => { await bomCheckStock(); console.log(JSON.stringify(calls)); })();""")
    assert json.loads(out) == [["/api/skill", {"name": "check"}]]


def test_o4_a_check_the_network_refused_says_so_and_never_says_stock_checked():
    refused = ("{state: {}, result: {results: [{line: 'X1', supplier: 'LCSC', error: 'Network error: Tunnel connection failed: 403 Forbidden'},"
               "{line: 'X1', supplier: 'Mouser', error: 'Network error: 403'}]}}")
    out = node(_check_harness(refused) + """
      S = {bom: []};
      (async () => { await bomCheckStock(); console.log(JSON.stringify(toasts)); })();""")
    toasts = json.loads(out)
    assert len(toasts) == 1 and toasts[0].startswith("Stock was not checked") and "LCSC" in toasts[0] and "403" in toasts[0]
    assert "Stock checked" not in toasts[0]
    half = ("{state: {}, result: {results: [{line: 'X1', supplier: 'LCSC', stock: 5}, {line: 'X1', supplier: 'Mouser', error: 'down'}]}}")
    out = node(_check_harness(half) + """
      S = {bom: []};
      (async () => { await bomCheckStock(); console.log(JSON.stringify(toasts)); })();""")
    assert json.loads(out)[0].startswith("Stock checked. 1 supplier lookup failed")


# ---------------------------------------------------------------- B15

def _unreadable_line(lte):
    key = next(l["key"] for l in store.bom_lines(lte) if (l.get("mpn") or "").strip() not in ("", "-", "—") and l["key"] != "")
    (store.pdir(lte) / "sources").mkdir(exist_ok=True)
    (store.pdir(lte) / "sources" / "junk.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")          # a PDF with no text in it (a scan)
    store.edit_bom(lte, key, "datasheet", "junk.pdf")
    return key


def test_b15_a_datasheet_that_could_not_be_read_is_marked_on_the_row(lte):
    from skills import verify_part
    key = _unreadable_line(lte)
    res = verify_part.verify(lte, key)
    assert res["verify"] == "unchecked" and res["datasheet_unreadable"] is True
    row = next(r for r in store.library_view(lte) if r["line"] == key)
    assert row["ds_unreadable"] is True
    out = node(f"""
      const l = {json.dumps({'key': key, 'refs': ['U1'], 'library': 'review', 'pins_status': 'unverified'})};
      S = {{library: [{json.dumps({**row, 'build_status': ''})}], bom: [l]}};
      const a = bomStatus(l); S.library[0].ds_unreadable = false; const b = bomStatus(l);
      console.log(JSON.stringify([a, b]));""")
    marked, plain = json.loads(out)
    assert marked["text"] == "Datasheet unreadable" and marked["tone"] == "warn"
    assert plain["text"] != "Datasheet unreadable"


def test_b15_a_datasheet_that_reads_clears_the_mark(lte, monkeypatch):
    from skills import verify_part
    key = _unreadable_line(lte)
    verify_part.verify(lte, key)
    assert next(r for r in store.library_view(lte) if r["line"] == key)["ds_unreadable"] is True
    monkeypatch.setattr(verify_part, "_judge", lambda project, line, ds: {"verify": "unchecked", "issues": "fine, readable"})
    verify_part.verify(lte, key)
    assert next(r for r in store.library_view(lte) if r["line"] == key)["ds_unreadable"] is False


def test_b15_a_found_datasheet_link_stays_on_the_line_when_the_download_fails(server, lte, monkeypatch):
    import jlc
    import sources
    key = next(l["key"] for l in store.bom_lines(lte) if (l.get("mpn") or "").strip() not in ("", "-", "—") and not l.get("datasheet_url"))
    url = "https://example.invalid/ds/found.pdf"
    monkeypatch.setattr(jlc, "part", lambda mpn: {"datasheet_url": url})

    def refuse(*a, **k):
        raise sources.SourceError("Tunnel connection failed: 403 Forbidden")
    monkeypatch.setattr(sources, "get", refuse)
    code, res = post(server, "/api/parts/datasheet", {"line": key}, lte)
    assert code == 200 and res["error"] and res["url"] == url
    code, state = get(server, "/api/state", lte)
    assert next(l for l in state["bom"] if l["key"] == key)["datasheet_url"] == url


# ---------------------------------------------------------------- W3 and B13 in a real browser, on real projects

CHROMIUM = "/opt/pw-browsers/chromium"


def _project(name, idea=False, pending=0, approved=0):
    import pathlib
    import project as pm
    pm.create(name, title=name)
    if idea:
        src = pathlib.Path(__file__).resolve().parent / "fixtures" / "led-chaser" / "idea.json"
        shutil.copy(src, store.pdir(name) / "idea.json")
        store.confirm_idea(name)
    for i in range(pending + approved):
        r = store.propose_bom(name, f"X{i + 1}", {"refs": [f"R{i + 1}"], "value": "10k", "description": "resistor", "package": "0603",
                                                  "mpn": f"RC0603FR-0710KL{i}"}, reason="t", new=True)
        if i >= pending:
            store.decide(name, r["id"], "approved")
    return name


# state -> (the one filled button on the page, the action it does)
W3_TABLE = [
    ("empty, idea not confirmed, nothing waiting", dict(), "Go to Idea", "go to the Idea page"),
    ("empty, idea not confirmed, 2 parts waiting", dict(pending=2), "Approve all", "approve the proposed parts"),       # U14: no card starts ticked
    ("empty, idea confirmed, nothing waiting", dict(idea=True), "Propose parts from the idea", "ask the agent for the parts"),
    ("empty, idea confirmed, 2 parts waiting", dict(idea=True, pending=2), "Approve all", "approve the proposed parts"),
    ("2 approved lines, library not built", dict(idea=True, approved=2),
     "BOM approved: 2 lines, 2 parts. Next: Ask the agent to write the schematic", "ask the agent for the schematic"),
]


@pytest.mark.parametrize("state,kw,primary,_what", W3_TABLE, ids=[r[0] for r in W3_TABLE])
def test_w3_the_primary_button_is_an_action_that_can_work_in_this_state(server, home, state, kw, primary, _what, altium_up):       # Altium open, as on the student's PC
    pw = pytest.importorskip("playwright.sync_api")
    if not os.path.exists(CHROMIUM):
        pytest.skip("no preinstalled Chromium")
    name = _project("w3p", **kw)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
        try:
            pg = b.new_page(viewport={"width": 1366, "height": 768})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"{server}/?project={name}")
            pg.wait_for_timeout(1200)
            pg.evaluate("go('workspace','bom')")
            pg.wait_for_timeout(600)
            filled = pg.eval_on_selector_all(".bom-view button.pri", "els => els.map(e => [e.innerText.trim(), e.disabled])")
            assert filled == [[primary, False]], (state, filled)          # exactly one filled button, enabled, and it is this one
            assert not errors, errors
            if primary == "Approve all":                                   # a tick makes Approve selected the filled one, and back
                pg.locator(".bom-view input[data-ptick]").first.check()
                filled = pg.eval_on_selector_all(".bom-view button.pri", "els => els.map(e => [e.innerText.trim(), e.getAttribute('aria-disabled')])")
                assert filled == [["Approve selected (1)", None]], filled
                pg.locator(".bom-view input[data-ptick]").first.uncheck()
                assert pg.eval_on_selector_all(".bom-view button.pri", "els => els.map(e => e.innerText.trim())") == ["Approve all"]
            if primary == "Confirm the idea":                              # and pressing it goes where the idea is confirmed
                pg.click(".bom-view button.pri")
                pg.wait_for_timeout(500)
                assert pg.inner_text("h1").strip() == "Idea"
        finally:
            b.close()


def test_w3_parts_waiting_for_approval_make_approving_them_the_next_step_not_proposing_more(server, home):
    name = _project("w3s", idea=True, pending=2)
    code, state = get(server, "/api/state", name)
    bom = next(s for s in state["stages"] if s["id"] == "bom")
    assert bom["next"]["label"] == "Approve the proposed parts" and "2 parts proposed, waiting for your approval" in bom["reason"]      # M5: one count wording (lines, parts)
    name = _project("w3t", idea=True)
    code, state = get(server, "/api/state", name)
    assert next(s for s in state["stages"] if s["id"] == "bom")["next"]["label"] == "Propose the parts"
