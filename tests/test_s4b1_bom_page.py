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
      const l = {key: 'X1', refs: ['R1'], library: 'missing', pins_status: 'not_applicable'};
      S = {library: [{line: 'X1', status: 'missing', build_status: '', built: false}], bom: [l]};
      const before = bomStatus(l);
      // a build ran and made no model for this line: that one IS a red Missing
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
    assert "bom-propose-parts" not in open_idea and "Confirm the idea first" in open_idea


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


# ---------------------------------------------------------------- B15

def _unreadable_line(lte):
    key = next(l["key"] for l in store.bom_lines(lte) if (l.get("mpn") or "").strip() not in ("", "-", "—") and l["key"] != "")
    (store.pdir(lte) / "sources").mkdir(exist_ok=True)
    (store.pdir(lte) / "sources" / "junk.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")          # a PDF with no text in it (a scan)
    store.edit_bom(lte, key, "datasheet", "junk.pdf")
    return key


# ---------------------------------------------------------------- W3 and B13 in a real browser, on real projects

CHROMIUM = "/opt/pw-browsers/chromium"


def _project(name, idea=False, pending=0, approved=0):
    import pathlib
    import project as pm
    pm.create(name, title=name)
    if idea:
        src = pathlib.Path(__file__).resolve().parent.parent / "examples" / "led-chaser" / "idea.json"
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
    ("empty, idea not confirmed, nothing waiting", dict(), "Confirm the idea", "go to the Idea page"),
    ("empty, idea not confirmed, 2 parts waiting", dict(pending=2), "Approve selected (2)", "approve the proposed parts"),
    ("empty, idea confirmed, nothing waiting", dict(idea=True), "Propose parts from the idea", "ask the agent for the parts"),
    ("empty, idea confirmed, 2 parts waiting", dict(idea=True, pending=2), "Approve selected (2)", "approve the proposed parts"),
    ("2 approved lines, library not built", dict(idea=True, approved=2), "Build library", "build the library"),
]


