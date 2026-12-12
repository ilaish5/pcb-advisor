"""s3b: B3 (selected buttons wake up after a tick), R4 (chips count only what happened), B5 (unsourced spec claim is marked).
Runs the whole kit.js + core.js + chat.js under node (skipped without node)."""
import json
import shutil
import subprocess

import pytest

from ui_whole import ui_source

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _run(body, tmp_path):
    f = tmp_path / "t.js"
    f.write_text(ui_source("js/kit.js", "js/core.js", "js/chat.js") + "\n" + body, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_r4_chips_count_each_verb_on_its_own(tmp_path):
    out = _run(r"""
const msg = acts => msgHTML({role: 'agent', ts: 'a', text: 'x', applied: acts});
const chips = h => [...h.matchAll(/<span class="chat-act ok"[^>]*>([^<]*)<\/span>/g)].map(m => m[1].replace(/&amp;/g, '&'));
console.log(JSON.stringify({
  rm: chips(msg(['idea.constrain:remove h1', 'idea.constrain:remove h2'])),
  mix: chips(msg(['idea.constrain:add h1', 'idea.constrain:add h2', 'idea.constrain:remove h3', 'idea.constrain:update h4'])),
  kept: chips(msg(['idea.propose:Power ("Power" is unchanged: it already says this)', 'idea.propose:Power ("Power" is unchanged: it already says this)', 'idea.propose:Size'])),
  one_rm: chips(msg(['idea.constrain:remove h1'])),
  one_kept: chips(msg(['idea.propose:Power ("Power" is unchanged: it already says this)'])),
}));""", tmp_path)
    assert out["rm"] == ["2 constraints removed (Save on the Idea page to confirm)"]
    assert out["mix"] == ["2 constraints proposed (Save on the Idea page to confirm)", "Constraint removed (Save on the Idea page to confirm)", "Constraint changed (Save on the Idea page to confirm)"]
    assert out["kept"] == ["2 requirements already there, unchanged", "Idea proposal: Size"]
    assert out["one_rm"] == ["Constraint removed (Save on the Idea page to confirm)"]
    assert out["one_kept"] == ["Requirement already there, unchanged: Power"]


def test_b5_mark_trigger(tmp_path):
    out = _run("""
const P = (reason, sources) => ({reason, sources});
console.log(JSON.stringify({
  sourced: propNoSource(P('Runs at 3.3 V and 500 mA', ['ds.pdf p.4'])),
  unsourced_numbers: propNoSource(P('Runs at 3.3 V and 500 mA', [])),
  unsourced_none_field: propNoSource({reason: 'Needs 10 µF decoupling'}),
  unsourced_no_claim: propNoSource(P('Fits the footprint you chose', [])),
  plain_digit: propNoSource(P('Use 2 of these per side', [])),
  no_reason: propNoSource(P('', [])),
  row: proposalRow({id: 'p1', ref: 'U1', reason: 'Max 5.5 V', nosrc: true}, false).includes('Value not backed by a datasheet'),
  row_ok: proposalRow({id: 'p1', ref: 'U1', reason: 'Max 5.5 V', nosrc: false}, false).includes('Value not backed by a datasheet'),
}));""", tmp_path)
    assert out == {"sourced": False, "unsourced_numbers": True, "unsourced_none_field": True, "unsourced_no_claim": False,
                   "plain_digit": False, "no_reason": False, "row": True, "row_ok": False}


def test_b3_tick_wakes_the_selected_buttons(tmp_path):
    out = _run("""
const fake = () => { const el = {attrs: {}, dataset: {}, disabled: false,
  setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; }}; return el; };
const b = fake(); b.attrs['aria-disabled'] = 'true'; b.disabled = true;
kitSetDisabled(b, false);
const woke = {aria: b.attrs['aria-disabled'], dis: b.disabled};
kitSetDisabled(b, true, 'why');
console.log(JSON.stringify({woke, off: {aria: b.attrs['aria-disabled'], dis: b.disabled, why: b.dataset.why}}));""", tmp_path)
    assert out == {"woke": {"dis": False}, "off": {"aria": "true", "dis": False, "why": "why"}}
