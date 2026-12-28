"""E2E 11/12 R-#1 / R-a: ONE next step. The header chip, the "+N more" list and the Next button are all the server's now[0]."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

JS = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"
SHELL = (JS / "shell.js").read_text(encoding="utf-8")
GONE = ["nextStepRaw", "firstStepEnsure", "vhNext", "pageNextBtn", "bomNextBtn", "idea-nextstep", "ideaNextHTML", "bomLibraryOpen"]


def _fn(src, name):
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


def _run(prog):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


STUBS = """
const esc = s => String(s == null ? '' : s), STAGE_TITLES = {idea: 'Idea', bom: 'BOM', sch: 'Schematic', pcb: 'Layout', rules: 'Rules', outputs: 'Outputs', checks: 'DFM'};
const btn = (l, o) => `<button data-kind="${o.kind}" data-to="${o.to}">${l}</button>`;
const menu = (m, items) => `<menu>${items.map(i => `<i>${i.label}</i>`).join('')}</menu>`;
const pvBusy = null, libBusyNow = () => '';
const nowList = () => (S && Array.isArray(S.now) ? S.now.filter(n => n && n.what) : []);
const stageOf = id => (S && Array.isArray(S.stages) ? S.stages.find(x => x && x.id === id) : null) || null;
"""
TAIL = """
const head = nowHeaderHTML(PAGE), b = stageNextBtn(PAGE);
console.log(JSON.stringify({
  chip: (head.match(/data-now="([^"]*)"/) || [])[1] || '',
  chipText: (head.match(/vh-now-t[^>]*>([^<]*)</) || [])[1] || '',
  more: [...head.matchAll(/<i>([^<]*)<\\/i>/g)].map(m => m[1]),
  btn: (b.match(/>([^<]*)</) || [])[1] || '', to: (b.match(/data-to="([^"]*)"/) || [])[1] || '', kind: (b.match(/data-kind="([^"]*)"/) || [])[1] || ''}));
"""


def _harness(now, stages, page):
    fns = "\n".join(_fn(SHELL, n) for n in ["nowView", "nowRest", "nowHeaderHTML", "nextStepOf", "stageNextBtn", "runBusyWhy"])
    return STUBS + "let S = %s;\nconst PAGE = %s;\n%s\n%s" % (json.dumps({"now": now, "stages": stages}), json.dumps(page), fns, TAIL)


NOW = [{"id": "stage:pcb", "what": "Finish the routing", "page": "pcb", "blocks": True, "why": "2 nets left open"},
       {"id": "bom:pins", "what": "14 parts' pins to check", "page": "bom"},
       {"id": "stage:outputs", "what": "Next: DFM", "page": "checks"}]
STAGES = [{"id": s, "state": "in_progress"} for s in ["idea", "bom", "sch", "pcb", "rules", "outputs", "checks"]]


@pytest.mark.parametrize("page", ["idea", "bom", "sch", "pcb", "rules", "outputs", "checks"])
def test_chip_list_and_button_say_the_same_item(page):
    for now in (NOW, NOW[1:], NOW[2:]):       # also after a stage finishes: the first item drops out and all three follow
        r = _run(_harness(now, STAGES, page))
        top = now[0]
        assert r["chip"] == top["id"] and r["chipText"] == top["what"]
        assert top["what"] not in r["more"]
        if top["page"] == page:
            assert r["btn"] == ""                 # the page is where the step is: the chip says it, no second button
        else:
            # E2E 20/12 #1: the button says the action only when its click starts it (run); else where it goes. The chip keeps the words.
            want = top["what"] if top.get("run") else "Go to " + {"idea": "Idea", "bom": "BOM", "sch": "Schematic", "pcb": "Layout", "rules": "Rules",
                                                                 "outputs": "Outputs", "checks": "DFM"}[top["page"]]
            assert r["btn"] == want and r["to"] == top["page"]


def test_after_routing_the_button_does_not_keep_the_old_step():
    r = _run(_harness(NOW[1:], STAGES, "pcb"))
    assert r["chipText"] == "14 parts' pins to check" and r["btn"] == "Go to BOM" and r["to"] == "bom"


def test_not_started_page_gets_the_one_filled_button_from_now():
    stages = [dict(s, state="not_started") if s["id"] == "sch" else s for s in STAGES]
    assert _run(_harness(NOW, stages, "sch"))["kind"] == "pri"
    assert _run(_harness(NOW, STAGES, "sch"))["kind"] == "pri"       # 16/12: the Now is the filled button on a started page too


def test_a_long_next_label_cannot_squeeze_the_header_now_away():
    """The Next button now carries now[0]'s words (long ones too): its width is capped, or the Now chip beside the title gets zero width."""
    css = (JS.parent / "styles" / "base.css").read_text(encoding="utf-8")
    rule = re.search(r"\.vh-next \.btn\{[^}]*\}", css).group(0)
    assert "max-width" in rule and "min-width:0" in rule
    assert "white-space:normal" in rule and "overflow:hidden" not in rule       # 20/12: a long label wraps between words, never clipped on both sides


def test_no_second_producer_of_next_remains():
    allsrc = "\n".join(p.read_text(encoding="utf-8") for p in JS.rglob("*.js"))
    css = (JS.parent / "styles" / "idea.css").read_text(encoding="utf-8")
    for name in GONE:
        assert name not in allsrc and name not in css, name
