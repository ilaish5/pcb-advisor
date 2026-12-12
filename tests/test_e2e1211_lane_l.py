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


def test_api_marks_only_altium_step_refusals_to_fade():
    src = (JS / "core.js").read_text(encoding="utf-8")
    assert "fade: /\\/altium/.test(String(path))" in src
