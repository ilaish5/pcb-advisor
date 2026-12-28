"""E-#S-2: a card whose quantity disagrees with its own text gets one warning and one action; no readable count says nothing."""
import pytest

import qty_text
import store


@pytest.mark.parametrize("text,n", [
    ("one per supply pin, 2 supply pins", 2), ("one per crystal pin (pins 1 and 3)", 2), ("one cap per supply pin (VDD1, VDD2)", 2),
    ("CC pull-downs pair", 2), ("LED x2", 2), ("2 x resistors", 2), ("both caps", 2), ("two LEDs, one each", 2), ("100nF x2", 2),
])
def test_count_patterns(text, n):
    assert qty_text.text_count(text) == n


@pytest.mark.parametrize("text", ["per datasheet", "5.1k per JLC", "2.2k pull-up", "0.1uF", "100nF, 10uF", "one per supply pin", "per datasheet, 2 pins",
                                  "gain x2", "", None,
                                  "Common-mode choke on the USB D+/D- pair", "ESD protection for both USB data lines", "Dual op-amp, both channels used"])
def test_no_count_or_values_say_nothing(text):
    assert qty_text.text_count(text) is None


def test_warning_directions_and_lists():
    assert qty_text.warning("x", "one per supply pin, 2 supply pins", ["C1"])
    assert not qty_text.warning("x", "one per supply pin, 2 supply pins", ["C1", "C2"])
    assert qty_text.warning("pull-down pair", "", ["R1", "R2", "R3"])
    assert not qty_text.warning("Decoupling (3x VDD; flash) and NRST cap", "", ["C1"] * 5)


def test_proposal_path_warns_and_action_is_wired(empty):
    rec = store.propose_bom(empty, "C1", {"refs": ["C1"], "value": "100nF", "role": "Decoupling"}, reason="one per supply pin, 2 supply pins", new=True)
    assert "2 parts" in rec["count_warning"] and rec["status"] == "pending"
    rec = store.propose_bom(empty, "R1", {"qty": 1, "value": "5.1k", "role": "CC pull-downs pair"}, new=True)
    assert "2 parts" in rec["count_warning"]
    rec = store.propose_bom(empty, "R5", {"refs": ["R5", "R6"], "value": "5.1k", "role": "CC pull-downs pair"}, new=True)
    assert "count_warning" not in rec
    rec = store.propose_bom(empty, "R9", {"refs": ["R9"], "value": "5.1k", "role": "pull-up per datasheet"}, new=True)
    assert "count_warning" not in rec


def test_a_note_on_the_card_is_read(empty):
    rec = store.propose_bom(empty, "R1", {"refs": ["R1"], "value": "5.1k", "role": "CC pull-downs", "note": "pull-downs pair"}, new=True)
    assert "2 parts" in rec["count_warning"]


def _render(body):
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    from ui_whole import ui_source
    src = ui_source("js/kit.js", "js/core.js", "js/chat.js") + body
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(src)
    r = subprocess.run([node, fh.name], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_the_action_shows_on_a_lone_card_and_in_a_list():
    out = _render("""
const mkc = (id, line, w) => ({id, kind: 'bom', status: 'pending', line, new: true, changes: {refs: [line], value: '5.1k', role: 'x'}, reason: 'r', count_warning: w});
const warned = mkc('p1', 'R1', 'says 2');
const a = diffHTML(warned);
const b = propListHTML([warned, mkc('p2', 'R2', '')]);
const c = propListHTML([mkc('p2', 'R2', '')]);
console.log(JSON.stringify([a.includes('data-act="prop-fix-qty"'), b.includes('data-act="prop-fix-qty"'), (b.match(/prop-fix-qty/g) || []).length, c.includes('prop-fix-qty'), b.includes('data-line="R1"')]));
""")
    assert out == "[true,true,1,false,true]"
    bom = open("ui/js/views/bom.js", encoding="utf-8").read()
    h = bom[bom.index("onAct('prop-fix-qty'"):]
    assert "d.line" in h.split("onAct('check-all'")[0] and "send(text" in h


def test_u4_the_card_title_says_the_quantity_changed():
    out = _render("""
const mkp = (before, changes, extra) => ({id: 'p1', kind: 'bom', status: 'pending', line: 'C1', before, changes, reason: 'r', ...(extra || {})});
const t = p => (diffHTML(p).match(/<h4>.*?<\\/h4>/) || [''])[0].replace(/<[^>]+>/g, '');
console.log(JSON.stringify([
  t(mkp({refs: ['C1', 'C2', 'C3'], role: 'a'}, {refs: ['C1', 'C2', 'C3', 'C4'], role: 'b'})),
  t(mkp({refs: ['C1', 'C2'], role: 'a'}, {refs: ['C1', 'C3'], role: 'b'})),
  t(mkp({sheets: ['a'], role: 'a'}, {sheets: ['a', 'b'], role: 'a'}))]));
""")
    first, second, third = __import__("json").loads(out)
    assert "quantity 3 to 4" in first and "role" in first and "designators" not in first
    assert "designators" in second and "quantity" not in second          # same count: the designators changed, not the quantity
    assert "(1 to 2)" in third
