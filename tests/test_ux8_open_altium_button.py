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
