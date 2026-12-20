"""UI review 21/12 (1366x768, chat open): source checks for the generic fixes. No node locally, so these read the sources;
the one server wording is checked by calling it."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = ROOT / "ui" / "js"
CSS = ROOT / "ui" / "styles"


def _read(p):
    return p.read_text(encoding="utf-8")


def _fn(src, name):
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


def test_settings_about_has_no_second_outputs_count():
    # the Outputs page says which files are out of date; Settings said "3 stale, 8 fresh, 4 unknown" beside its "2 out of date"
    about = _fn(_read(JS / "update.js"), "aboutHTML")
    assert "'Outputs'" not in about and "o.counts" not in about and "stale" not in about


def test_stale_board_reason_names_no_drc_rule():
    import store
    src = _read(ROOT / "scripts" / "store.py")
    assert "that check counted DRC Un-Routed" not in src
    assert "the board changed since its last check, so it is not known whether every connection is routed" in src
    assert callable(getattr(store, "route_block", None))


def test_step_button_tooltips_name_no_internal_folder_or_file_type():
    pv = _read(JS / "views" / "previews.js")
    assert ".advisor-backup" not in pv                                     # the student sees "the backup folder of the project"
    steps = re.search(r"\n\s*draw: \{url: '/api/altium/draw-schematic'.*?\n\};", pv, re.S)
    block = steps.group(0) if steps else pv
    titles = re.findall(r"title: (['\"])(.*?)(?<!\\)\1", block)
    assert titles, "the step buttons have titles"
    assert not [t for _, t in titles if "PcbDoc" in t], "a step button's tooltip says 'board file', not PcbDoc"


def test_header_dot_goes_with_the_words_the_next_button_already_says():
    fn = _fn(_read(JS / "shell.js"), "nowHeaderHTML")
    assert fn.index("const dup") < fn.index("const dotc")
    assert re.search(r"const dotc = dup \? '' :", fn)


def test_project_menu_report_says_what_it_is_for():
    shell = _read(JS / "shell.js")
    line = next(ln for ln in shell.splitlines() if "act: 'report-project'" in ln)
    assert "title:" in line and "developer" in line


def test_dfm_zip_note_gives_the_reason_not_a_pointer_to_another_page():
    checks = _read(JS / "views" / "checks.js")
    assert "the reason is on Outputs" not in checks
    assert re.search(r'dfm-zip-why">\$\{esc\(held\)\}', checks)


def test_status_cells_wrap_so_the_row_actions_stay_in_view():
    out = _read(CSS / "outputs.css")
    assert re.search(r"\.out-tbl \.c-lin\{white-space:normal\}", out) and ".out-tbl .c-lin{white-space:nowrap}" not in out
    bom = _read(CSS / "bom.css")
    assert re.search(r"\.bom-tbl td\.c-st\{white-space:normal", bom)
