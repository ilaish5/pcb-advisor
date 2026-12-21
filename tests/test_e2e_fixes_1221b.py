"""Live recheck 21/12: a finding by its name and never raw markdown; a JLC zip older than the outputs is marked and made again before DFM;
the Outputs and BOM tables fit at 1366 px; a refusal's sentences are joined with a period; plain words for the OutJob button.
No node here: the UI parts are checked in the source."""
import os
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "altium")]

import jlc_upload  # noqa: E402
import ledger  # noqa: E402
import readiness  # noqa: E402
import stages  # noqa: E402
import store  # noqa: E402


def _js(name):
    return (ROOT / "ui" / "js" / name).read_text(encoding="utf-8")


def _css(name):
    return (ROOT / "ui" / "styles" / name).read_text(encoding="utf-8")


@pytest.fixture()
def empty(tmp_path, monkeypatch):
    import workspace
    monkeypatch.setattr(workspace, "project_dir", lambda name=None: tmp_path / "p")
    (tmp_path / "p").mkdir()
    return "p"


# ---------------------------------------------------------------- 1. a finding by its name, never raw markdown

def test_1_a_finding_is_stored_without_markdown(empty, monkeypatch):
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: None)
    it = ledger.add(empty, "k", "hand_step", "Check the IC pins:** 3 and 4", "**Why**: the `U1` pins\nsee [the sheet](x)")
    assert it["title"] == "Check the IC pins: 3 and 4"
    assert "**" not in it["detail"] and "`" not in it["detail"] and "\n" in it["detail"] and "the sheet" in it["detail"]


def test_1_the_list_and_the_chat_name_a_finding_by_its_words():
    view = _js("views/ledger.js")
    assert '<span class="chip m">${esc(it.id)}</span> <strong>' not in view          # no bare id chip above the sentence
    assert "<strong>${esc(plain(it.title) || it.id)}</strong>" in view and "esc(plain(it.detail)" in view
    kit = _js("kit.js")
    assert "const lgPlain = " in view and "function lgName(id)" in kit and "typeof lgPlain === 'function' ? lgPlain(it.title) : it.title" in kit
    assert "if (m[1] === 'ledger.track' && /^F-\\d+$/.test(rest) && typeof lgName === 'function') rest = lgName(rest);" in _js("chat.js")


def test_1_the_ui_rule_is_the_servers():
    kit = _js("views/ledger.js")
    rule = re.search(r"const lgPlain = t => String\(t \|\| ''\)\.replace\(/(.*?)/g,", kit).group(1)
    assert rule == r"\{\{src:[^}]*\}\}|\{\{ref:([^}]*)\}\}|\*\*|__|`|\[([^\]]*)\]\([^)]*\)" == ledger._MARK.pattern


# ---------------------------------------------------------------- 2. a JLC zip older than the outputs

def _zip_setup(tmp_path, monkeypatch, zip_age, gerber_age):
    now = time.time()
    z = tmp_path / "order.zip"
    z.write_bytes(b"x")
    os.utime(z, (now - zip_age, now - zip_age))
    g = tmp_path / "b.GTL"
    g.write_bytes(b"x")
    os.utime(g, (now - gerber_age, now - gerber_age))
    monkeypatch.setattr(jlc_upload, "order_zip_path", lambda p: z)
    monkeypatch.setattr(jlc_upload, "_NEWEST", {})
    monkeypatch.setattr(jlc_upload, "find_set", lambda p: {"gerbers": [(g, g.stat())], "drills": [], "roots": []})
    import workspace
    monkeypatch.setattr(workspace, "project_dir", lambda name=None: tmp_path)
    return z


def test_2_a_zip_older_than_the_gerbers_is_stale(tmp_path, monkeypatch):
    _zip_setup(tmp_path, monkeypatch, zip_age=3600, gerber_age=60)
    assert jlc_upload.zip_stale("p") is True and stages._order_zip_state("p") == "stale"


def test_2_a_zip_made_after_its_files_is_not(tmp_path, monkeypatch):
    _zip_setup(tmp_path, monkeypatch, zip_age=60, gerber_age=3600)
    assert jlc_upload.zip_stale("p") is False and stages._order_zip_state("p") == "made"


def test_2_the_gerber_zip_is_judged_by_the_gerbers_alone(tmp_path, monkeypatch):
    z = _zip_setup(tmp_path, monkeypatch, zip_age=600, gerber_age=3600)
    (tmp_path / "exports").mkdir()
    (tmp_path / "exports" / "p_cpl.csv").write_text("x")          # a CPL made after the zips: the order zip holds it, the Gerber zip does not
    assert jlc_upload.zip_stale("p") is True
    assert jlc_upload.zip_stale("p", z, with_csv=False) is False


def _outputs(monkeypatch, zip_state):
    monkeypatch.setattr(store, "manufacturing_warning", lambda p: "")
    monkeypatch.setattr(store, "manufacturing_block", lambda p: "")
    monkeypatch.setattr(store, "pins_warning", lambda p: "")
    monkeypatch.setattr(readiness, "summary", lambda p, b=None: {"ready": True, "open": 0, "items": [], "drc": {}})
    monkeypatch.setattr(readiness, "board_state", lambda p: {"text": "", "kind": ""})
    monkeypatch.setattr(stages, "_order_zip_state", lambda p: zip_state)
    return stages.outputs_stage("x", {"exports": [{"name": "a.zip"}]})


def test_2_next_makes_the_zip_again_before_dfm(monkeypatch):
    st = _outputs(monkeypatch, "stale")
    assert st["state"] == "issues" and st["next"]["label"] == "Make the JLC zip again" and st["next"]["run"] == "jlc_zip_again"
    assert "older than these files" in st["reason"]
    st = _outputs(monkeypatch, "missing")
    assert st["state"] == "issues" and st["next"]["label"] == "Download for JLC (zip)"
    st = _outputs(monkeypatch, "made")
    assert st["state"] == "clean" and st["next"]["label"] == "Next: DFM"
    assert "jlc_zip_again: '[data-act=\"jlc-order-zip\"]'" in _js("shell.js")


def test_2_the_zip_row_and_dfm_say_out_of_date():
    src = (ROOT / "scripts" / "model.py").read_text(encoding="utf-8")
    assert 'e["zip_stale"] = jlc_upload.ZIP_STALE_WHY' in src
    out = _js("views/outputs.js")
    assert "${f.zip_stale ? tag('Out of date', 'warn', f.zip_stale) : outLineage(f)}" in out          # in the Status column, never beside "Current"
    assert "${f.zip_stale && !showLin ? ' ' + tag('Out of date', 'warn', f.zip_stale) : ''}" in out
    info = (ROOT / "scripts" / "jlc_upload.py").read_text(encoding="utf-8")
    assert '{"layer": "Out of date", "ext": path.name, "level": "problem", "why": ZIP_STALE_WHY}' in info     # DFM step 1 is not Done


# ---------------------------------------------------------------- 3, 4. the tables fit at 1366 px

def test_3_the_outputs_row_keeps_download_whole():
    out = _js("views/outputs.js")
    assert "label: 'Generate in Altium'" in out and "Generate the outputs in Altium first" not in out
    assert ".out-tbl .row-acts>.btn,.out-tbl .row-acts>.out-dl{flex:none}" in _css("outputs.css")


def test_4_the_bom_table_fits_without_a_sideways_scroll():
    css = _css("bom.css")
    assert ".bom-tbl td.c-st .tag{white-space:normal;max-width:100%;height:auto;min-height:20px" in css and ".bom-tbl td.c-st .btn{white-space:nowrap}" in css
    assert "@container (max-width:860px){.bom-tbl td.c-sup{white-space:normal;min-width:6rem}" in css
    assert "@container (max-width:560px){.bom-tbl th:last-child,.bom-tbl td:last-child{display:none}}" in css      # the icons stay at 1366 px


# ---------------------------------------------------------------- 5. sentences joined with a period

def test_5_a_refusal_and_what_follows_are_two_sentences():
    import bridge
    assert bridge._then("make the board bigger or use fewer parts", "The board file was put back.") == \
        "make the board bigger or use fewer parts. The board file was put back."
    assert bridge._then("done.", " Next.") == "done. Next."
    src = (ROOT / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
    assert 'err = BridgeError(sentence(msg))' in src
    assert 'str(exc) + (" The board' not in src and 'res["problems"][0] + (" The board' not in src


# ---------------------------------------------------------------- 6. plain words for the OutJob button

def test_6_no_generate_outjob():
    for f in ("views/outputs.js", "palette.js"):
        assert "Generate OutJob" not in _js(f)
    assert "btn('Make the output settings file'," in _js("views/outputs.js")


@pytest.mark.parametrize("zip_state,words,run", [("stale", "Make the JLC zip again", "jlc_zip_again"), ("missing", "Download for JLC (zip)", "jlc_zip")])
def test_2_the_header_next_is_the_zip_not_dfm(monkeypatch, zip_state, words, run):
    """The live symptom: Next said "Add a DFM report" while the zip was old. derive_now passes a clean stage by, so the zip keeps Outputs open."""
    out = _outputs(monkeypatch, zip_state)
    st = [stages._stage(s, "clean") for s in ("idea", "bom", "sch", "pcb", "rules")] + [out, stages.checks_stage({})]
    first = stages.derive_now({}, st)[0]
    assert first["id"] == "stage:outputs" and first["what"] == words and first["run"] == run
    assert "DFM report" not in first["what"]


def test_5_the_page_ends_a_summary_before_the_board_changed_note():
    assert "const endDot = t => { t = String(t || '').trim(); return !t || /[.!?:]$/.test(t) ? t : t + '.'; };" in _js("views/previews.js")
    assert "'Altium: ' + (typeof endDot === 'function' ? endDot : String)(lp.summary) : 'Altium placed the parts.') + (lp.stale ? ' The board changed" in _js("views/previews.js")


def test_2_dfm_step_one_says_out_of_date():
    src = _js("views/checks.js")
    assert "const old = gaps.find(m => m.layer === 'Out of date');" in src and "${tag('Out of date', 'warn')} ${esc(old.why)}" in src
