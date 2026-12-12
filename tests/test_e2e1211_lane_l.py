"""Lane L (live run 12/12 batch K): L-toast, L-checkagain, L-advice."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

UI = pathlib.Path(__file__).resolve().parent.parent / "ui"
JS = UI / "js"


def _node(prog):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _fn(path, name):
    src = path.read_text(encoding="utf-8")
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


FAKE_DOM = """
const mk = () => { const e = {children: [], classList: {contains: c => (e.className || '').split(' ').includes(c)}, hidden: true, textContent: '',
  className: '', setAttribute() {}, appendChild(c) { e.children.push(c); return c; }, append(...c) { e.children.push(...c); } }; return e; };
const T = mk();
global.document = {createElement: mk};
global.$ = () => T;
global.window = {};
global.failureView = (m, o) => ({title: (o && o.title) || 'x', sentence: '', raw: String(m)});
global.addEventListener = () => {};
"""


def _toast_prog(tail):
    src = (JS / "core.js").read_text(encoding="utf-8")
    fade = re.search(r"let TOAST_FADE_MS = \d+;", src).group(0)
    return FAKE_DOM + fade + "\n" + _fn(JS / "core.js", "toast") + tail


def test_a_failure_toast_with_fade_goes_by_itself_and_one_without_stays():
    prog = _toast_prog("""
TOAST_FADE_MS = 50;
toast('Altium is showing its Sign In window', null, {bad: true, title: 'The Altium step did not run', fade: true});
const shown = !T.hidden;
setTimeout(() => {
  const faded = T.hidden;
  toast('Could not archive the project', null, {bad: true});
  setTimeout(() => { console.log(JSON.stringify([shown, faded, T.hidden])); process.exit(0); }, 200);
}, 200);
""")
    assert _node(prog) == [True, True, False]


def test_gate_check_again_only_asks_altium_if_it_is_reachable():
    """L-checkagain: the gate's button makes exactly one /api/altium/reach call (a GET) and no POST (no board or ledger re-check)."""
    src = (JS / "shell.js").read_text(encoding="utf-8")
    handler = re.search(r"onAct\('altium-recheck'.*?\n", src).group(0)
    prog = """
const calls = [];
global.api = async (path, body, opts) => { calls.push([path, body === undefined ? 'GET' : 'POST']); return {reachable: true, state: 'ok'}; };
global.document = {hidden: false};
global.window = {};
let altiumReach = {state: 'modal', reachable: false};
const altiumPollSync = () => {};
const altiumDown = () => altiumReach.reachable === false;
global.toast = () => {};
global.render = () => {};
global.renderThread = () => {};
let handler;
const onAct = (n, f) => { handler = f; };
""" + "async " + _fn(JS / "shell.js", "altiumProbe") + handler + """
handler().then(() => console.log(JSON.stringify(calls)));
"""
    assert _node(prog) == [["/api/altium/reach", "GET"]]


def test_signin_advice_names_the_real_cause_and_the_fix(tmp_path):
    """L-advice: Altium's own reminder (about every 2 minutes); sign in once or work offline (Preferences > Data Management)."""
    import doctor
    from test_doctor import FakeProbe
    p = FakeProbe(tmp_path, windows=True, sign_in_episodes=lambda: 3)
    (line,) = [c for c in doctor.run(p)["checks"] if c["id"] == "altium-signin"]
    d = line["detail"]
    assert "Altium's own reminder" in d and "2 minutes" in d
    assert "Preferences > Data Management > Servers / Altium account" in d and "Work offline" in d
    assert "http" not in d and len(d) < 330


def test_api_marks_only_altium_step_refusals_to_fade():
    src = (JS / "core.js").read_text(encoding="utf-8")
    assert "fade: /\\/altium/.test(String(path))" in src
