"""E2E 11/12 R-#3: an action's success lands in the page's one notice area (a "last result" chip), not in a second 3.6 s toast."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

JS = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"
KIT = (JS / "kit.js").read_text(encoding="utf-8")
CORE = (JS / "core.js").read_text(encoding="utf-8")


def _fn(src, name):
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


def _run(prog):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _prog(body, with_area=True):
    area = ""
    if with_area:
        area = ("const status = {html: '', getAttribute: k => 'pcb', querySelector: () => null, querySelectorAll: () => [], insertAdjacentHTML(_, h) { this.html += h; }};"
                "const view = {querySelector: s => s === '.pv-status' ? status : null};")
    else:
        area = "const view = {querySelector: () => null};"
    return ("const kesc = s => String(s), NA_OPEN = {}, NA_TYPES = {problem: 'Needs you', check: 'Checks', info: 'Good to know'};\n"
            "const $ = s => s === '#view' ? view : (s === '#toast' ? tEl : null); const tEl = {hidden: true, classList: {contains: () => false}, setAttribute() {}, appendChild() {}, set textContent(v) {}};\n"
            + area + "\n"
            + "let NA_RESULT = null, NA_FAIL = null;\n" + re.search(r"const naResultChip = .*\n", KIT).group(0)
            + "".join(re.search(r"const %s = .*\n" % n, KIT).group(0) for n in ("naWords", "naTip", "NA_ROW_CHARS", "NA_RANK", "naChipId"))
            + "\n".join(_fn(KIT, n) for n in ["naResult", "noticeArea"])
            + "\nconst naShort = (t, n) => String(t).slice(0, n || 64);\n" + _fn(CORE, "toast") + "\n" + body)


def test_a_success_goes_to_the_notice_area_not_a_toast():
    out = _run(_prog("""
const bad = []; window = {}; document = {createElement: () => ({appendChild() {}, classList: {add() {}}})};
toast('Stock checked: 3 of 4 in stock');
console.log(JSON.stringify({toastShown: !tEl.hidden, inArea: status.html.includes('Stock checked'),
  again: (toast('Gerber zip made'), status.html.includes('Gerber zip made')), redraw: noticeArea('pcb', []), other: noticeArea('bom', [])}));
"""))
    assert out["toastShown"] is False and out["inArea"] and out["again"]
    assert "Gerber zip made" in out["redraw"] and "Stock checked" not in out["redraw"]      # kept across redraws, replaced by the next result
    assert "Gerber zip made" not in out["other"]                                            # another page does not show it


def test_without_a_notice_area_or_for_a_failure_the_toast_stays():
    out = _run(_prog("""
window = {}; document = {createElement: () => ({appendChild() {}, classList: {add() {}}})};
toast('Saved');
console.log(JSON.stringify({shown: !tEl.hidden}));
""", with_area=False))
    assert out["shown"] is True


def test_a_failure_stays_a_toast_and_leaves_the_notice_area_alone():
    out = _run(_prog("""
window = {};
const el = () => ({appendChild() {}, append() {}, setAttribute() {}, classList: {add() {}}, style: {}});
document = {createElement: el};
const failureView = m => ({title: 'Failed', sentence: '', raw: String(m)});
toast('Failed to save the file');
toast('Error: Altium is busy', null, {bad: true});
console.log(JSON.stringify({shown: !tEl.hidden, area: status.html}));
"""))
    assert out["shown"] is True and out["area"] == ""      # shown as a toast; nothing was put in the area
    assert 'data-result' not in out["area"] and "if (!bad && !warn && !action && typeof naResult" in CORE
