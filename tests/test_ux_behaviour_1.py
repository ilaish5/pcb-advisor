"""UX 1 (commit 148ac7e, adjusted by b098927): the student who has no Altium project linked
 - sees the "not linked" banner only on the Altium stages (Schematic .. Checks), never on Idea, BOM or Settings;
 - is told to create or link a project in Settings (the server's text, read over HTTP);
 - gets no "Open Settings" button while already on Settings.
Runs the whole kit, core and ready files in node against a stub banner element, and a real serve.py for the text."""
import json
import threading
import urllib.request

import pytest

from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/ready.js")

SCRIPT = r"""
const host = {hidden: true, innerHTML: '', dataset: {}, onclick: null};
const realQ = document.querySelector;
document.querySelector = s => s === '#ready' ? host : realQ(s);
let _main = '', _side = '';
const mainView = () => _main, sideView = () => _side;
const LINK = %s, ALT = {id: 'altium', title: 'Altium is not found.', fix: 'Set the folder.', page: 'settings', instance: 'b'};
function look(main, probs, tried) {
  _main = main; _side = ''; readyTried = !!tried; readyAll = probs; host.hidden = true; host.innerHTML = ''; host.dataset.k = '';
  readyShownNow.clear(); readyShownBefore = new Set();
  readyShow();
  return {shown: !host.hidden, html: host.innerHTML};
}
const out = {};
for (const v of ['idea', 'bom', 'settings', 'sch', 'pcb', 'rules', 'outputs', 'checks', 'skills']) out[v] = look(v, [LINK]).shown;
out.skills_after_action = look('skills', [LINK], true).shown;
out.settings_after_action = look('settings', [LINK], true).shown;
out.settings_altium = look('settings', [ALT]);
out.sch_altium = look('sch', [ALT]);
console.log(JSON.stringify(out));
"""


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _link_problem(server, project):
    with urllib.request.urlopen(f"{server}/api/readiness?project={project}", timeout=20) as r:
        probs = json.loads(r.read())["problems"]
    return [p for p in probs if p["id"] == "link"]


def test_unlinked_banner_text_offers_create_or_link(server, empty):
    (p,) = _link_problem(server, empty)
    assert "create an Altium project or link the .PrjPcb" in p["fix"] and p["page"] == "settings"


def test_banner_shows_only_on_altium_stages_and_has_no_settings_button_on_settings(server, empty, tmp_path):
    (p,) = _link_problem(server, empty)
    o = run_ui(FILES, SCRIPT % json.dumps(p), tmp_path)
    for v in ("idea", "bom", "settings", "skills"):
        assert o[v] is False, v
    for v in ("sch", "pcb", "rules", "outputs", "checks"):
        assert o[v] is True, v
    assert o["skills_after_action"] is True and o["settings_after_action"] is False
    assert o["settings_altium"]["shown"] is True and "data-ready-page" not in o["settings_altium"]["html"]
    assert 'data-ready-page="settings"' in o["sch_altium"]["html"] and "Open Settings" in o["sch_altium"]["html"]
