"""S1 UI: ONE Now in the header's fixed slot; the page's notice area reads the same record through the same function."""
import json
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _read(rel):
    return (JS / rel).read_text(encoding="utf-8")


def _now_block():
    shell = _read("shell.js")
    i = shell.index("/* ---------- THE one Now (S1)")
    j = shell.index("\n}\n", shell.index("function nowHeaderHTML")) + 3
    return shell[i:j]


def _run(script, tmp_path):
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


NOW = [{"id": "idea:changed", "what": "Idea changed after you confirmed it: re-confirm it", "why": "Re-confirming re-reads the board size.", "page": "idea",
        "act": "go:idea", "blocks": False, "tone": "warn"},
       {"id": "bom:proposals", "what": "2 proposed parts waiting for your approval", "why": "Approve them on the BOM page", "page": "bom", "act": "go:bom", "blocks": False, "tone": "warn"},
       {"id": "stage:rules", "what": "Apply the rules", "why": "1 rule below the JLC minimum", "page": "rules", "act": "go:rules", "blocks": True, "tone": "bad"}]


@needs_node
def test_the_header_and_the_notice_row_are_built_from_one_function_over_one_record(tmp_path):
    stubs = ("const STAGE_TITLES={idea:'Idea',bom:'BOM',rules:'Rules'};const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/\"/g,'&quot;');"
             "const btn=(label,o)=>`<button data-to=\"${o.to||''}\" title=\"${esc(o.title||'')}\">${esc(label)}</button>`;"
             "const menu=(t,items)=>`<menu>${items.map(i=>`<i data-to=\"${i.attrs.to}\" title=\"${esc(i.title)}\">${esc(i.label)}</i>`).join('')}</menu>`;"
             f"let S={{now:{json.dumps(NOW)}}};")
    script = (stubs + _now_block() + ";const out={};"
              "for (const here of ['idea','bom','sch']) {"
              "  const h = nowHeaderHTML(here);"
              "  const c = nowChip(S.now[0].id, here);"
              "  out[here] = {h, c, v: nowView(S.now[0], here)};"
              "}"
              "out.bom2 = nowChip('bom:proposals','bom', {panel:'<p>x</p>'});"
              "out.none = nowChip('nope','bom');"
              "process.stdout.write(JSON.stringify(out));")
    o = _run(script, tmp_path)
    for here in ("idea", "bom", "sch"):
        v, h, c = o[here]["v"], o[here]["h"], o[here]["c"]
        if here == "idea":
            assert c is None and v["text"] in h and v["go"] is None and 'data-act="stage-next"' not in h.split("<menu>")[0]     # Q-#5: the header's Now on its own page has no chip repeating it
            assert 'data-act="now-open"' in h                                                                # C48 (16/12): there its words open the notice that answers them
            continue
        assert c["label"] == v["text"] and c["title"] == v["title"] and c["tone"] == v["tone"]       # same words, same state
        assert v["text"] in h and v["title"].replace('"', "&quot;") in h
        if here == "idea":
            assert v["go"] is None and "stage-next" not in c["acts"] and 'class="vh-now-t link"' not in h     # on its own page: no trip to itself
        else:
            assert v["go"]["to"] == "idea" and v["go"]["label"] == "Go to Idea"                               # the same action in both
            assert 'data-to="idea"' in c["acts"] and 'data-to="idea"' in h and "Go to Idea" in c["acts"]
        assert "+2 more" in h or "<menu>" in h                                                                  # the rest of the list is one click away
    assert o["bom2"]["panel"] == "<p>x</p>" and o["bom2"]["label"] == NOW[1]["what"] and o["bom2"]["k"] == "now:bom:proposals"
    assert o["none"] is None


@needs_node
def test_the_header_shows_a_blocker_as_bad_and_nothing_when_the_list_is_empty(tmp_path):
    stubs = ("const STAGE_TITLES={rules:'Rules'};const esc=s=>String(s);const btn=()=>'';const menu=()=>'';"
             f"let S={{now:{json.dumps([NOW[2]])}}};")
    o = _run(stubs + _now_block() + ";const a=nowHeaderHTML('pcb');S.now=[];process.stdout.write(JSON.stringify([a,nowHeaderHTML('pcb')]));", tmp_path)
    assert 'class="vh-now bad"' in o[0] and "more" not in o[0] and o[1] == ""


def test_the_pages_that_own_a_now_fact_take_their_words_from_the_record():
    assert "nowHeaderHTML(sid || '', next)" in _read("kit.js") and '<div class="vh-tt"><h1>${kesc(o.title)}</h1>${typeof nowHeaderHTML' in _read("kit.js")
    assert "nowChip('idea:changed', 'idea')" in _read("views/idea.js") and "nowChip('idea:waiting', 'idea')" in _read("views/idea.js")
    assert "nowChip('bom:proposals', 'bom'" in _read("views/bom.js")
    assert "nowChip('bom:pins', 'bom'" in _read("views/pins.js")
    chat = _read("chat.js")
    assert "nowRecord('idea:waiting')" in chat and 'data-act="stage-next" data-to="${esc(n.page)}"' in chat      # "Save on the Idea page" is a link
    assert "nowList()[0]" in chat                                                                              # the chip speaks the header's Now


def test_the_header_item_cannot_grow_the_header():
    css = (REPO / "ui" / "styles" / "base.css").read_text(encoding="utf-8")
    i = css.index(".vh-now{")
    rule = css[i:css.index("}", i)]
    assert "height:30px" in rule and "max-width" in rule and ".vh-now-t{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" in css


def test_the_one_now_in_a_real_browser_at_two_sizes():
    import os
    import sys
    if not (shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0):
        pytest.skip("node or its playwright module is not available")
    e2e = REPO / "tests" / "e2e_js"
    srv = subprocess.Popen([sys.executable, str(e2e / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(e2e / "s1_now.js"), url], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()
