"""F-dialog-dup: when the dialog shows an error, the hint (the same rule sentence) is hidden: the rule shows once."""
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

CORE = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "core.js").read_text(encoding="utf-8")

JS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage();
  await pg.setContent('<body></body>');
  await pg.addScriptTag({content: process.env.SRC});
  const out = await pg.evaluate(async () => {
    const RULE = 'Use English letters, digits, spaces, - and _ only.';
    askText({title: 'New project', label: 'Name', confirm: 'Create', hint: RULE, validate: v => /^[a-z ]+$/.test(v.trim()) ? null : (v.trim() ? RULE : 'Give a name')});
    const dlg = document.querySelector('dialog'), inp = dlg.querySelector('input'), err = dlg.querySelector('.in-err'), hint = dlg.querySelector('.in-hint');
    const shown = el => !!el && !el.hidden && getComputedStyle(el).display !== 'none';
    const res = {empty: [shown(hint), shown(err) && !!err.textContent]};
    inp.value = 'שלום'; inp.dispatchEvent(new Event('input'));
    res.bad = [shown(hint), shown(err) && !!err.textContent, err.textContent];
    inp.value = 'ok name'; inp.dispatchEvent(new Event('input'));
    res.good = [shown(hint), shown(err) && !!err.textContent];
    return res;
  });
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def test_the_rule_shows_once_when_the_error_shows():
    if not (shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0):
        pytest.skip("node or its playwright module is not available")
    src = re.search(r"const esc = .*?\n", CORE).group(0) + re.search(r"function askText\(.*?\n\}\n", CORE, re.S).group(0)
    r = subprocess.run(["node", "-e", JS], capture_output=True, text=True, timeout=90, env={**os.environ, "SRC": src})
    assert r.returncode == 0, r.stderr[-2000:]
    o = json.loads(r.stdout)
    assert o["empty"] == [True, False]                  # nothing wrong yet: the hint is the guidance
    assert o["bad"][:2] == [False, True]                # the error is showing: the hint is not
    assert o["good"] == [True, False]                   # fixed: the hint is back
