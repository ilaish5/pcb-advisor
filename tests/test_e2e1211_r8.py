"""E2E 11/12 R-#8 / R-b: the Check board chip's colour comes from the WORST class present: JLC-reject = red, JLC-accept = amber, cosmetic only = neutral.
R-#8: findings are one chip of the page's notice area, never a second dock."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"
PV = (JS / "views" / "previews.js").read_text(encoding="utf-8")


def _fn(src, name):
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


def _run(prog):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _bc(reject=0, accept=0, cosmetic=0, unclassified=0):
    return {"JLC-reject": reject, "JLC-accept": accept, "cosmetic": cosmetic, "unclassified": unclassified}


CASES = [(_bc(cosmetic=4), ""), (_bc(accept=2, cosmetic=4), "warn"), (_bc(reject=1, accept=3), "bad"), (_bc(unclassified=1, cosmetic=2), "bad")]


@pytest.mark.parametrize("bc,tone", CASES)
def test_drc_chip_tone_is_the_worst_class_present(bc, tone):
    total = sum(bc.values())
    prog = ("const plural = (n, o) => n + ' ' + o + (n === 1 ? '' : 's'); const pcbFileGone = () => false;\n"
            "const outReady = () => ({drc: {state: 'checked', by_class: %s}});\n%s\n"
            "%s\nconsole.log(JSON.stringify(drcSummary({total: %d, complete: true})));" % (json.dumps(bc), _fn(PV, "drcSummary"), re.search(r"const drcClassTone = .*\n", PV).group(0), total))
    assert _run(prog)["tone"] == tone


@pytest.mark.parametrize("bc,tone", CASES)
def test_the_step_answer_has_the_same_tone(bc, tone):
    total = sum(bc.values())
    prog = "%s\n%s\nconsole.log(JSON.stringify(pvResultTone('drc', {total: %d, complete: true, by_class: %s, unrouted: 0})));" % (
        re.search(r"const drcClassTone = .*\n", PV).group(0), _fn(PV, "pvResultTone"), total, json.dumps(bc))
    assert _run(prog) == (tone or "")


def test_an_incomplete_or_stale_check_is_never_milder_than_amber():
    cos = json.dumps(_bc(cosmetic=4))
    prog = "%s\n%s\nconsole.log(JSON.stringify(pvResultTone('drc', {total: 4, complete: false, by_class: %s, unrouted: 0})));" % (
        re.search(r"const drcClassTone = .*\n", PV).group(0), _fn(PV, "pvResultTone"), cos)
    assert _run(prog) == "warn"
    prog = ("const plural = (n, o) => n + ' ' + o; const pcbFileGone = () => false; const outReady = () => ({drc: {state: 'checked', by_class: %s}});\n%s\n%s\n"
            "console.log(JSON.stringify(drcSummary({total: 4, complete: true, stale: true})));" % (cos, re.search(r"const drcClassTone = .*\n", PV).group(0), _fn(PV, "drcSummary")))
    out = _run(prog)
    assert out["tone"] == "warn" and "check it again" in out["text"]


def test_unrouted_nets_stay_red_and_an_answer_without_classes_is_never_milder():
    prog = "%s\n%s\nconsole.log(JSON.stringify([pvResultTone('drc', {total: 3, unrouted: 3, by_class: %s}), pvResultTone('drc', {total: 3, unrouted: 0})]));" % (
        re.search(r"const drcClassTone = .*\n", PV).group(0), _fn(PV, "pvResultTone"), json.dumps(_bc(cosmetic=0)))
    assert _run(prog) == ["bad", "bad"]


def test_the_server_step_answer_carries_the_classes():
    src = (REPO / "scripts" / "board_results.py").read_text(encoding="utf-8")
    assert 'res["by_class"] = readiness.classify(' in src


LEDGER = (JS / "views" / "ledger.js").read_text(encoding="utf-8")
KIT = (JS / "kit.js").read_text(encoding="utf-8")


def _chip(L, lims=0, card="<section>card</section>"):
    prog = ("const esc = s => String(s); let S = {ledger: %s}; const ledgerCardHTML = () => %s; const ledgerOpenCount = items => items.filter(i => i.status === 'open').length;\n"
            "const ledgerLimits = %s;\n%s\nconsole.log(JSON.stringify(ledgerChip('pcb')));" % (json.dumps(L), json.dumps(card), json.dumps([{"page": "pcb", "status": "missing"}] * lims), _fn(LEDGER, "ledgerChip")))
    return _run(prog)


def test_findings_are_one_chip_whose_count_is_the_open_count():
    c = _chip({"items": [{"status": "open"}, {"status": "open"}, {"status": "closed"}], "counts": {}})
    assert c["k"] == "findings" and c["type"] == "problem" and c["tone"] == "" and "2 open findings" in c["label"] and "card" in c["panel"]
    assert _chip({"items": [], "counts": {}}, card="") is None                       # nothing to say: no chip
    assert "not automated" in _chip({"items": [], "counts": {}}, lims=2)["label"]
    assert _chip({"items": [], "error": "x"})["tone"] == "bad"                       # an unreadable list is never folded away silently


def _visit(has_area, has_findings=True, redraw=False):
    prog = ("const esc = s => String(s); let ledgerDockPage = '', inserted = [];\n"
            "const noticeArea = (p, items) => %s ? '<div class=\"pv-status\">chip</div>' : '';\n"
            "const stale = {removed: false, remove() { this.removed = true; }};\n"
            "const header = {insertAdjacentHTML: (w, h) => inserted.push(h)};\n"
            "const container = {querySelectorAll: () => [], querySelector: s => s === '[data-na-auto]' ? (%s ? stale : null) : s === 'header.vh' ? header : s === '.pv-status' ? (%s ? {} : null) : null};\n"
            "%s\nledgerVisit(container, 'pcb');\nconsole.log(JSON.stringify({inserted, removed: stale.removed}));"
            % (json.dumps(has_findings), json.dumps(redraw), json.dumps(has_area), _fn(LEDGER, "ledgerVisit")))
    return _run(prog)


def test_every_global_ledger_js_uses_is_declared():
    """A removed declaration made every page render throw (render failed on stage:idea). ledger.js must declare what ledgerVisit reads."""
    assert re.search(r"^let ledgerDockPage\b", LEDGER, re.M)
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "-e", "const src = require('fs').readFileSync(%s, 'utf8'); new Function('S', src + '\\n;void ledgerDockPage;');" % json.dumps(str(JS / "views" / "ledger.js"))], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_a_page_without_a_notice_area_still_gets_its_findings_chip():
    """Empty Layout/Schematic, Rules error, Library, Skills draw no notice area of their own: the one generic place adds it under the header."""
    out = _visit(has_area=False)
    assert len(out["inserted"]) == 1 and "data-na-auto" in out["inserted"][0] and "pv-status" in out["inserted"][0]
    assert _visit(has_area=True)["inserted"] == []                          # a page with its own area is not given a second one
    assert _visit(has_area=False, has_findings=False)["inserted"] == []     # nothing to say: nothing added
    assert _visit(has_area=True, redraw=True)["removed"] is True            # the page drew its own after ours: ours goes


def test_no_second_dock_remains_and_the_notice_area_asks_for_the_chip():
    allsrc = "\n".join(p.read_text(encoding="utf-8") for p in JS.rglob("*.js"))
    css = "\n".join(p.read_text(encoding="utf-8") for p in (JS.parent / "styles").glob("*.css"))
    for name in ["data-ledger-auto", "ledgerDockHTML", "ledgerDockSet", "ledgerAppendCard", "pv-findings", "pv-fd", "fd-wrap"]:
        assert name not in allsrc and name not in css, name
    assert "ledgerChip(page)" in re.search(r"function noticeArea\(.*?\n\}\n", KIT, re.S).group(0)
    assert "naOpen(page, 'findings', true)" in LEDGER       # the chat link ("ledger-show") opens that chip, in the line or inside "more"
