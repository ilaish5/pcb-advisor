"""P17 (A10, A36, A3): the library build names the lines that carry a note, puts the note in their status, and tells its progress."""
import json
import re
import shutil
import subprocess
import threading
import urllib.request
from pathlib import Path

import pytest

import serve
import store
from altium import bridge
from test_partlib import prep, proj, fake_fetch  # noqa: F401  (proj is a fixture)

ROOT = Path(__file__).resolve().parent.parent
PAGES = (ROOT / "ui" / "js" / "views" / "pages.js").read_text(encoding="utf-8")
BOM = (ROOT / "ui" / "js" / "views" / "bom.js").read_text(encoding="utf-8")


def _offset_entry(name):
    text = f"Production (CPL/DFM): footprint {name}: the 3D model's body is off the pad centre by 1.48 mm (x +1.48, y +0.00); check"
    return {"issues": [text], "findings": [{"code": "body_to_pad_centre", "text": text}], "built": True, "status": "warn"}


def _write_manifest(home, proj, patch):
    p = home / "projects" / proj / "library" / "manifest.json"
    man = json.loads(p.read_text(encoding="utf-8"))
    for key, entry in patch.items():
        man.setdefault(key, {}).update(entry)
    p.write_text(json.dumps(man), encoding="utf-8")
    return man


def test_labels_say_what_the_note_is_in_a_few_words():
    assert store.library_issue_labels(_offset_entry("J1")) == ["3D model offset"]
    assert store.library_issue_labels({"issues": ["EasyEDA C2843: not downloaded"]}) == ["EasyEDA C2843: not downloaded"]
    assert store.library_issue_labels({"issues": ["footprint SOT-23: the body size was not read (no 3D model, no drawn outline); the courtyard covers the pads only"]})         == ["footprint SOT-23: the body size was not read (no 3D model…"]
    assert store.library_issue_labels({"issues": ["vendor zip foo.zip was not used: bad zip file"]}) == ["vendor zip foo.zip was not used: bad zip file"]
    cath = store.library_issue_labels({"issues": ["the cathode of D1 is pin 2, but the generated footprint marks pin 1 as the cathode"]})[0]
    assert cath.endswith("…") and len(cath) <= 61 and "the cathode of D1 is pin 2, but the" in cath and not cath[:-1].endswith(" ")
    assert cath[:-1] in "the cathode of D1 is pin 2, but the generated footprint marks pin 1 as the cathode" and not cath[:-1].endswith("generate")
    assert store.library_issue_labels({"built_issues": ["the IntLib was not compiled and installed"]}) == ["the IntLib was not compiled and installed"]
    assert store.library_issue_labels({"issues": [], "built": True}) == []


def test_the_groups_name_the_lines_and_clear_with_the_data(proj, home):
    prep(proj, fetcher=fake_fetch([]))
    keys = [l["key"] for l in store.bom_lines(proj)][:2]
    refs = [r for l in store.bom_lines(proj) if l["key"] in keys for r in (l.get("refs") or [l["key"]])]
    for k in store.library_manifest(proj):
        _write_manifest(home, proj, {k: {"issues": [], "findings": [], "built_issues": []}})
    assert store.library_issue_groups(proj) == []
    _write_manifest(home, proj, {k: _offset_entry("FP" + k) for k in keys})
    groups = store.library_issue_groups(proj)
    assert groups == [{"refs": refs, "what": "3D model offset"}]
    assert serve.library_issue_count(proj) == 2
    rows = {r["line"]: r for r in store.library_view(proj)}
    assert all(rows[k]["issue_what"] == ["3D model offset"] for k in keys)


def test_the_build_answer_carries_the_groups_and_the_progress_endpoint_answers(proj, monkeypatch):
    from http.server import ThreadingHTTPServer
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    seen = {}

    def build(project):
        bridge.report_progress({"text": "Step 2 of 3: compiling the IntLib and installing it in Altium"})
        bridge.report_progress({"text": "Altium is working", "elapsed": 12.0})
        seen.update(serve.LIB_PROGRESS[project])
        return {"built": 1, "lines": 1, "issues": []}
    monkeypatch.setattr(bridge, "build_library", build)
    monkeypatch.setattr(store, "library_issue_groups", lambda p: [{"refs": ["J1", "J2"], "what": "3D model offset"}])
    try:
        req = urllib.request.Request(f"{base}/api/library/build?project={proj}", method="POST", data=b"{}", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read())
        assert body["issue_groups"] == [{"refs": ["J1", "J2"], "what": "3D model offset"}]
        assert seen["text"] == "Step 2 of 3: compiling the IntLib and installing it in Altium. Altium is working, 0:12"
        with urllib.request.urlopen(f"{base}/api/library/progress?project={proj}", timeout=20) as r:
            assert json.loads(r.read()) == {"running": False}          # nothing runs after the build
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_page_names_the_lines_and_the_status_carries_the_note():
    assert "issue_groups" in PAGES and "libIssueGroupsText" in PAGES
    assert "library issues, see their status" not in PAGES
    assert "tone: (r.issue_groups || []).length ? 'warn' : 'ok'" in PAGES
    assert "bomLibNoteTag(l)" in BOM and "r.issue_what" in BOM
    assert "libProg" in BOM and "/api/library/progress" in PAGES


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_build_button_is_wired_and_its_message_names_the_lines(tmp_path):
    assert "onAct('libbuild'" in PAGES                       # the three Build library buttons act through it
    i = PAGES.index("function libIssueGroupsText")
    j = PAGES.index("onAct('libprepare'")
    block = PAGES[i:j]                                       # libIssueGroupsText and the libbuild handler
    script = ("let done;let libNote=null;const altiumCreating=false;const toast=()=>{};const refsLabel=r=>r.join(', ');const onAct=(n,f)=>{if(n==='libbuild')handler=f;};let handler;"
              "const libRun=async(k,p,d)=>{done=d;};" + block +
              "(async()=>{await handler();const a=done({built:24,lines:24,issues_lines:2,issue_groups:[{refs:['J1','J2'],what:'3D model offset'}],notices:['N.']}),"
              "b=done({built:3,lines:3,issues_lines:0,issue_groups:[],notices:[]});process.stdout.write(JSON.stringify([a,b]));})();")
    f = tmp_path / "t.js"
    f.write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    a, b = json.loads(r.stdout)
    assert "J1, J2: 3D model offset" in a and "library issues, see their status" not in a and a.endswith("N.")
    assert a.startswith("Library built: 24 of 24 lines, IntLib installed in Altium. Check J1, J2: 3D model offset (see their Status).")
    assert b == "Library built: 3 of 3 lines, IntLib installed in Altium." and "Check" not in b


def test_the_libbuild_handler_names_the_lines_through_the_helper_even_without_node():
    m = re.search(r"const libBuildRun = .*?\nonAct\('libbuild'.*?\n\}\);", PAGES, re.S)       # UX 22: the handler waits for a creating project, then runs libBuildRun
    assert m, "no libbuild handler"
    h = m.group(0)
    assert "libRun('build', '/api/library/build'" in h and "libIssueGroupsText(r.issue_groups)" in h and "r.notices" in h
    assert "library issues, see their status" not in h


def test_progress_has_a_step_for_preparing_and_a_moving_clock(proj, monkeypatch):
    monkeypatch.setitem(serve.LIB_PROGRESS, proj, {"running": True, "text": "Starting"})
    serve._lib_progress(proj, {"text": "Step 2 of 4: making 5 symbols and footprints in Altium"})
    serve._lib_progress(proj, {"text": "Altium is working", "elapsed": 42.0})
    assert serve.LIB_PROGRESS[proj]["text"] == "Step 2 of 4: making 5 symbols and footprints in Altium. Altium is working, 0:42"
    serve._lib_progress(proj, {"text": "Altium is working", "elapsed": 75.0})
    assert serve.LIB_PROGRESS[proj]["text"].endswith("Altium is working, 1:15")
    src = (ROOT / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
    assert "preparing the parts" in src and "of {steps}" in src and "of 3:" not in src
