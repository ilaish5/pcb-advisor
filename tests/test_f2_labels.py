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
    import re
    m = re.search(r"^\.m\{([^}]*)\}", css, re.M)
    assert m and "var(--f-ui)" in m.group(1) and "tabular-nums" in m.group(1)       # numbers in the UI font (the mono font has the slashed zero)
    assert '"zero" 0' not in css


def test_next_button_names_action_only_when_it_runs():
    """E2E 20/12 #1: the button says the action only with a run the page has a button for; the page's own button keeps its gates (pvBusy,
    the Altium link, the open constraint targets: pvStepBtn), so the Next never re-checks them."""
    sh = (ROOT / "ui/js/shell.js").read_text(encoding="utf-8")
    seg = sh[sh.index("function stageNextBtn"):sh.index("async function nextRunPress")]
    assert "NEXT_RUN_BUTTON[n.run] ? n.run : null" in seg and "'Go to ' + STAGE_TITLES[n.to]" in seg


def test_chat_next_he_has_new_schematic_label():
    chat = (ROOT / "ui/js/chat.js").read_text(encoding="utf-8")
    assert "'Ask the agent to write the schematic':" in chat


def test_dfm_zip_text_matches_button():
    checks = (ROOT / "ui/js/views/checks.js").read_text(encoding="utf-8")
    assert "Outputs writes one zip" not in checks
