"""UX 8: the shortcut next to the project name opens the project in Altium; grey and inert until one is linked."""
import json
import subprocess

import pytest

from test_wave4_verify_fixes import _fn, _node_bin, _src


def _run(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_button_state_follows_the_link(tmp_path):
    shell = _src("js/shell.js")
    script = ("globalThis.addEventListener = () => {};\nglobalThis.document ={addEventListener() {}, querySelector() { return null; }, documentElement: {}};\n"
              "globalThis.window = globalThis; globalThis.localStorage = {getItem() { return null; }, setItem() {}};\n"
              + _src("js/kit.js") + "\nvar ALTIUM_DATA = null;\n" + _fn(shell, "navAltiumBtn") + r"""
const out = {};
out.none = navAltiumBtn();
ALTIUM_DATA = {linked: null}; out.unlinked = navAltiumBtn();
ALTIUM_DATA = {linked: {project_file: 'C:/p/A.PrjPcb', exists: false}}; out.gone = navAltiumBtn();
ALTIUM_DATA = {linked: {project_file: 'C:/p/A.PrjPcb', exists: true}}; out.linked = navAltiumBtn();
console.log(JSON.stringify(out));
""")
    out = _run(script, tmp_path)
    for k in ("none", "unlinked", "gone"):
        assert 'data-act' not in out[k] and 'aria-disabled="true"' in out[k] and "off" in out[k], k
        assert "No Altium project linked yet - link it in Settings" in out[k]
    assert 'data-act="open-altium"' in out["linked"] and 'aria-disabled="false"' in out["linked"]
    assert " off" not in out["linked"] and "Open this project in Altium" in out["linked"]


def test_nav_wires_the_button_and_the_action():
    shell = _src("js/shell.js")
    assert "navAltiumBtn()" in _fn(shell, "navHTML")
    assert "onAct('open-altium'" in shell and "/api/altium/open-project" in shell


_STUBS = r"""
var ACTIONS = {}; var onAct = (n, f) => { ACTIONS[n] = f; };
var timers = []; globalThis.setTimeout = (f, ms) => { timers.push([f, ms]); return 1; };
var toasts = []; var toast = (m) => { toasts.push(m); };
var mkBtn = (cls, text) => { const c = new Set(cls); return {classList: {toggle: (k, on) => on ? c.add(k) : c.delete(k), contains: k => c.has(k)}, textContent: text, has: k => c.has(k)}; };
var buttons = []; var document = {querySelectorAll: () => buttons};
var api;
"""


def test_open_altium_shows_progress_until_altium_says_the_project_is_open(tmp_path):
    """A5: failure -> no toast, no busy mark. Success -> busy on the icon and the button until the status check says open (polled every 3 s),
    at most 3 minutes; a second click while waiting asks Windows again."""
    shell = _src("js/shell.js")
    start = shell.index("let altiumOpeningUntil")
    code = _STUBS + shell[start:shell.index("\n});", shell.index("onAct('open-altium'")) + 4].replace("let altiumOpeningUntil", "var altiumOpeningUntil").replace("const ", "var ")
    script = code + r"""
(async () => {
  const icon = mkBtn(['btn', 'icon'], ''), lab = mkBtn(['btn', 'link'], 'Open in Altium'); buttons = [icon, lab];
  const out = {}; let calls = [], open = false, now = 1000000; Date.now = () => now;
  const busy = () => icon.has('working') && lab.has('working');
  api = async () => { throw new Error('gone'); };
  try { await ACTIONS['open-altium'](); } catch (e) { out.threw = true; }
  out.failToasts = toasts.length; out.failBusy = icon.has('working') || lab.has('working');
  api = async (path) => { calls.push(path); return path.includes('status') ? {open} : {ok: true}; };
  await ACTIONS['open-altium']();
  out.busy0 = busy(); out.label = lab.textContent; out.toast = toasts[0]; out.pollMs = timers[0][1];
  // 100 s later, still not open: still busy (the 20 s of round 1 was too short)
  now += 100000; await timers.shift()[0]();
  out.busy100 = busy();
  // second click while waiting asks again
  await ACTIONS['open-altium'](); out.opens = calls.filter(c => c.includes('open-project')).length;
  // the status check says open: busy clears
  open = true; now += 3000; while (timers.length) await timers.shift()[0]();
  out.afterOpen = icon.has('working') || lab.has('working'); out.labAfter = lab.textContent;
  // cap: never opens -> clears after 3 minutes
  open = false; await ACTIONS['open-altium'](); now += 179000; await timers.shift()[0](); out.busyJustBeforeCap = busy();
  now += 2000; while (timers.length) await timers.shift()[0]();
  out.afterCap = icon.has('working') || lab.has('working');
  console.log(JSON.stringify(out));
})();
"""
    out = _run(script, tmp_path)
    assert out["threw"] and out["failToasts"] == 0 and not out["failBusy"]
    assert out["busy0"] and out["label"] == "Waiting for Altium..." and out["pollMs"] == 3000
    assert "minute or two" in out["toast"] and "up to a minute" not in out["toast"]
    assert out["busy100"] and out["opens"] == 2
    assert not out["afterOpen"] and out["labAfter"] == "Open in Altium"
    assert out["busyJustBeforeCap"] and not out["afterCap"]


def test_nav_icon_keeps_the_busy_class_across_a_redraw(tmp_path):
    shell = _src("js/shell.js")
    script = ("globalThis.addEventListener = () => {};\nglobalThis.document ={addEventListener() {}, querySelector() { return null; }, documentElement: {}};\n"
              "globalThis.window = globalThis; globalThis.localStorage = {getItem() { return null; }, setItem() {}};\n"
              + _src("js/kit.js") + "\nvar ALTIUM_DATA = {linked: {project_file: 'C:/p/A.PrjPcb', exists: true}};\nvar altiumOpeningUntil = 0;\n"
              + "const altiumOpening = () => Date.now() < altiumOpeningUntil;\n" + _fn(shell, "navAltiumBtn") + r"""
const out = {idle: navAltiumBtn()}; altiumOpeningUntil = Date.now() + 5000; out.busy = navAltiumBtn();
console.log(JSON.stringify(out));
""")
    out = _run(script, tmp_path)
    assert "working" not in out["idle"] and "working" in out["busy"]


def test_create_shows_progress_while_altium_works_and_restores_after(tmp_path):
    """A5: the row said 'Not linked' for ~30 s while Altium created the project."""
    pages = _src("js/views/pages.js")
    code = _STUBS + "var altiumCreating = false; var libNote = null; var libBuildRun = async () => {}; var ALTIUM_DATA = null, ALTIUM_ERR = null; var pgBase = s => s; var pgLinkChanged = async () => {};\n" \
        + pages[pages.index("onAct('altium-create'"):pages.index("onAct('altium-unlink'")]
    script = code + r"""
(async () => {
  const note = {textContent: 'Not linked', isConnected: true};
  const el = {disabled: false, innerHTML: 'Create an Altium project', isConnected: true, parentElement: {querySelector: () => note}};
  Object.defineProperty(el, 'textContent', {set(v) { this.innerHTML = v; }});
  const seen = {};
  api = async () => { seen.btn = el.innerHTML; seen.note = note.textContent; seen.flag = altiumCreating; throw new Error('x'); };
  await ACTIONS['altium-create'](el);
  seen.btnAfter = el.innerHTML; seen.noteAfter = note.textContent; seen.flagAfter = altiumCreating; seen.disabled = el.disabled;
  console.log(JSON.stringify(seen));
})();
"""
    out = _run(script, tmp_path)
    assert out["btn"] == "Creating the Altium project..." and out["note"] == "Creating in Altium..." and out["flag"]
    assert out["btnAfter"] == "Create an Altium project" and out["noteAfter"] == "Not linked" and not out["flagAfter"] and not out["disabled"]
    assert "altiumCreating ? 'Creating in Altium...'" in _fn(pages, "setAltiumHTML")      # a redraw during the wait keeps the line


def test_settings_has_a_labelled_open_button():
    linked = _fn(_src("js/views/pages.js"), "altLinkedHTML")
    assert "Open in Altium" in linked and "act: 'open-altium'" in linked
