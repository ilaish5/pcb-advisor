"""F2: a label says what its click does (C16, C43), counts are not slashed (C21)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sch_primary = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")


def test_c16_next_label_is_the_pages_primary_button_label():
    from scripts import stages
    src = (ROOT / "scripts/stages.py").read_text(encoding="utf-8")
    assert "Write the netlist" not in src
    assert "Ask the agent to write the schematic" in src
    assert "btn('Ask the agent to write the schematic'" in sch_primary
    assert stages is not None


def test_c43_dfm_zip_button_runs_the_zip():
    checks = (ROOT / "ui/js/views/checks.js").read_text(encoding="utf-8")
    assert "Make it on Outputs" not in checks and "Make it again on Outputs" not in checks
    assert "act: 'jlc-order-zip'" in checks and "Download for JLC (zip)" in checks


def test_c21_counts_not_slashed():
    css = (ROOT / "ui/styles/base.css").read_text(encoding="utf-8")
    assert 'tabular-nums' in css and '"zero" 0' in css
