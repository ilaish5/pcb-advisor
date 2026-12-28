"""UX 8 (commit a84315a): the student sees an Open-in-Altium button next to the project name: grey with a tooltip until a project is linked,
and a click on it asks the server to open the linked project. Runs the whole kit, core and shell files in node."""
from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js")

SCRIPT = r"""
(async () => {
  PROJECTS = [{name: 'demo', title: 'Demo'}]; PROJECT = 'demo'; S = {idea: {}, bom: [], chat: [], stage: 'idea'};
  const out = {};
  const btn = () => (navHTML().match(/<button[^>]*data-nav="openaltium"[^>]*>/) || [''])[0];
  ALTIUM_DATA = {linked: null}; out.unlinked = btn();
  ALTIUM_DATA = {linked: {project_file: 'C:/p/A.PrjPcb', exists: true}}; out.linked = btn();
  out.inRow = /<div class="projrow">.*data-nav="openaltium"/s.test(navHTML());
  const calls = [], toasts = [];
  globalThis.fetch = async (url, init) => { calls.push([String(url), init && init.method, init && init.body]); return {ok: true, json: async () => ({ok: true})}; };
  toast = (t) => toasts.push(t);
  // P22 (A5): after the open the action polls Altium's status every 3 s for up to 3 minutes; that poll is not under test here (tests/test_ux8_open_altium_button.py
  // drives it), and a live timer would keep node running for those 3 minutes: no timers.
  globalThis.setTimeout = () => 1;
  await ACTIONS['open-altium']({});
  out.calls = calls; out.toasts = toasts;
  console.log(JSON.stringify(out));
})();
"""


def test_button_is_grey_until_linked_and_click_posts_to_the_server(tmp_path):
    o = run_ui(FILES, SCRIPT, tmp_path)
    assert "data-act" not in o["unlinked"] and 'aria-disabled="true"' in o["unlinked"] and " off" in o["unlinked"]
    assert "No Altium project linked yet - link it in Settings" in o["unlinked"]
    assert 'data-act="open-altium"' in o["linked"] and 'aria-disabled="false"' in o["linked"] and " off" not in o["linked"]
    assert "Open this project in Altium" in o["linked"]
    assert o["inRow"] is True
    assert len(o["calls"]) == 1 and o["calls"][0][0].startswith("/api/altium/open-project?") and o["calls"][0][1] == "POST"
    assert "project=demo" in o["calls"][0][0]
    assert o["toasts"] == ["Opening the project in Altium. Altium can take a minute or two to open it."]      # P22 (A5, 3aced8f): the text says how long it can take
