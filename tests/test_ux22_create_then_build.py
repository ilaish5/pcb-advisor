"""UX 22 (C74, C75, engineer-S3 FRICTION), on main's notice-area UI: the project creation shows a lasting row on the BOM page, the Build
library button waits for it, a refused Build library goes on by itself after the create, and after a finished build "Next: Schematic" is the
filled button. Node is not required: these read the source (the behaviour itself is checked live)."""
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"


def _src(name):
    return (JS / name).read_text(encoding="utf-8")


def test_the_bom_page_shows_a_lasting_creating_row_and_holds_the_build_button():
    bom = _src("views/bom.js")
    live = bom[bom.index("function bomLive"):bom.index("function bomTop")]
    assert "altiumCreating" in live and "creating the project" in live and 'role="status"' in live
    assert "altiumCreating" in bom[bom.index("const build = btn("):bom.index("if (!t.lines) return viewHeader")]


def test_a_refused_build_goes_on_by_itself_after_the_project_is_created():
    pages = _src("views/pages.js")
    create = pages[pages.index("onAct('altium-create'"):pages.index("onAct('altium-unlink'")]
    assert "const resume = !!(libNote && /No Altium project is linked/.test(libNote.text))" in create
    assert "if (resume && ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file) await libBuildRun();" in create
    assert create.index("await pgLinkChanged();") < create.index("libBuildRun()")      # the build starts after the link is read back
    build = pages[pages.index("onAct('libbuild'"):pages.index("onAct('libprepare'")]
    assert "altiumCreating" in build and "libBuildRun()" in build


def test_next_schematic_is_the_filled_button_after_a_finished_build():
    shell = _src("shell.js")
    fn = shell[shell.index("function stageNextBtn"):shell.index("onAct('stage-next'")]
    assert "n.to === 'sch'" in fn and "l.library === 'ok' || l.library === 'std'" in fn and "libBusyNow" in fn
    assert "kind: (here && here.state === 'not_started') || built ? 'pri' : 'line'" in fn
