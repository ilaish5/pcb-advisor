"""ONE notice area for every screen (kit.js noticeArea): a chip row under the page header, on the page's own column, grouped by type, the
details in a panel under the row. Idea, BOM, Schematic, Layout, Rules, Outputs, DFM, Sources and Settings all use it; none of them draws its own
banner strip for a notice."""
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
UI = REPO / "ui"


def _src(rel):
    return (UI / rel).read_text(encoding="utf-8")


KIT = _src("js/kit.js")
PAGES = {
    "idea": ("js/views/idea.js", "noticeArea('idea'"),
    "bom": ("js/views/bom.js", "noticeArea('bom'"),
    "sources": ("js/views/pages.js", "noticeArea('sources'"),
    "settings": ("js/views/pages.js", "noticeArea('settings'"),
    "checks": ("js/views/checks.js", "noticeArea('checks'"),
    "outputs": ("js/views/outputs.js", "pvPageNotices('outputs'"),
    "rules": ("js/views/rules.js", "pvPageNotices('rules'"),
    "sch": ("js/views/previews.js", "pvStatusRow('sch'"),
    "pcb": ("js/views/previews.js", "pvStatusRow('pcb'"),
}


def _fn(text, name):
    i = text.index(f"function {name}(")
    return text[i:text.index("\n}\n", i) + 3]


def test_the_notice_area_is_one_function_with_real_buttons_and_aria():
    fn = _fn(KIT, "noticeArea")
    assert 'aria-expanded="${open === c.k}"' in fn and "aria-controls=" in fn           # a chip with a panel is a real button
    assert 'type="button"' in fn and 'data-act="pv-chip"' in fn
    assert 'role="region"' in fn and "hidden" in fn                                       # the panel is a region, hidden until opened
    assert 'role="group"' in fn                                                           # the row and each group are named groups
    assert "NA_TYPES" in KIT and all(t in KIT for t in ("problem", "check", "info"))      # split by type, problems first
    assert "const pvStatusRow = noticeArea" in _src("js/views/previews.js")               # the previews' row IS this function, not a second system


def test_every_page_draws_its_notices_through_the_one_area():
    for page, (rel, call) in PAGES.items():
        assert call in _src(rel), f"{page}: {call} not found in {rel}"


def test_the_chip_row_css_is_shared_and_on_the_page_column():
    css = _src("styles/notices.css")
    assert re.search(r"\.pv-status\{[^}]*padding:0 24px", css) and re.search(r"\.pv-status-panel\{[^}]*margin:0 24px", css)
    assert "notices.css" in _src("index.html")
    assert ".pv-status{" not in _src("styles/previews.css")                               # one definition of the row, not two


def test_no_page_keeps_a_banner_strip_for_a_notice():
    """banner() stays for a failure that replaces a whole body and for rows inside a panel; the pages' notices are chips."""
    rules = _src("js/views/rules.js")
    assert "banner(" not in rules.replace("errorLine(", "")
    out = _src("js/views/outputs.js")
    assert out.count("banner(") == 1 and "function outNcProposal" in out[:out.index("banner(")]       # only the NC proposal card, inside its chip's panel
    bom = _src("js/views/bom.js")
    assert "banner(" not in bom.replace("errorLine(", "")
    checks = _src("js/views/checks.js")
    assert not re.search(r"banner\(\{tone: '(warn|info)'", checks.replace("function dfmPendingHTML", "")) or checks.count("banner({tone: 'info'") == 1   # the pending-report rows, in a panel
    assert "pv-note\" data-limit-refusal" not in checks and "pv-note\" data-limit-refusal" not in _src("js/views/pages.js")


def test_the_gates_of_other_stages_are_not_banners_or_chips_on_the_wrong_page():
    out = _src("js/views/outputs.js")
    fn = _fn(out, "outBlockNote")
    assert "where === 'sch'" in fn and "const mine = items.length || bulk.length || g.page === 'sch'" in fn and ": null;" in fn     # Schematic: only what the schematic can act on
    assert "Constraint:" in out                                                                                          # the empty internal name is cleaned, not shown


def test_dfm_does_not_repeat_outputs_pin_lists():
    checks = _src("js/views/checks.js")
    notices = _fn(checks, "dfmNotices")
    assert "pinRisksHTML" not in notices and "page: 'outputs'" in notices                  # a link chip, the list stays on Outputs
    body = checks[checks.index("function dfmHTML") if "function dfmHTML" in checks else 0:]
    assert "${typeof pinRisksHTML === 'function' ? pinRisksHTML() : ''}" not in body


def test_findings_fold_the_same_way_on_every_page():
    led = _src("js/views/ledger.js")
    fn = _fn(led, "ledgerAppendCard")
    assert "ledgerDockHTML(page, true)" in fn and "ledgerCardHTML(page);\n  if (!html) return;\n  const w" not in fn


def test_info_is_not_drawn_as_a_warning():
    bom = _src("js/views/bom.js")
    assert "text: 'Extended fee', tone: ''" in bom                                         # a fee is a fact, not a fault
    pages = _src("js/views/pages.js")
    assert "tag('Shared'" not in pages and "src-group" in pages                            # one group row, not a tag on every shared document


def test_the_chip_markup_in_a_real_browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:      # no browser installed here
            pytest.skip(str(e))
        pg = b.new_page()
        pg.set_content("<body></body>")
        pg.add_script_tag(path=str(UI / "js" / "kit.js"))
        html = pg.evaluate("""() => noticeArea('demo', [
            {k: 'a', type: 'info', label: 'A fact', title: 'a', panel: '<p>pa</p>'},
            {k: 'b', type: 'problem', tone: 'warn', label: 'A problem <x>', title: 'b', panel: '<p>pb</p>', acts: '<button class="btn">Fix</button>'},
            {k: 'c', type: 'check', tone: 'ok', label: 'A check'},
            {k: 'd', label: 'Go there', page: 'outputs'}, null], '× aside')""")
        pg.set_content(html)
        order = pg.evaluate("() => [...document.querySelectorAll('.pv-status .pv-chip')].map(c => c.innerText.trim())")
        assert order == ["A problem <x>", "A check", "A fact", "Go there"]                 # problems, then checks, then facts; the label is escaped
        assert pg.evaluate("() => [...document.querySelectorAll('.na-group')].map(g => g.dataset.type)") == ["problem", "check", "info"]
        btn = pg.locator('[data-act="pv-chip"][data-k="b"]')
        assert btn.get_attribute("aria-expanded") == "false"
        panel_id = btn.get_attribute("aria-controls")
        assert pg.locator(f"#{panel_id}").get_attribute("hidden") is not None             # closed: the panel is hidden
        assert pg.locator("#" + panel_id).get_attribute("role") == "region"
        assert pg.locator(".pv-chip-acts .btn").inner_text() == "Fix"                      # a decision stays beside its chip
        assert pg.locator("button.pv-chip-link[data-page='outputs']").count() == 1         # a link chip goes to its page
        assert pg.locator(".pv-aside").inner_text() == "× aside"
        pg.set_content(pg.evaluate("() => noticeArea('demo', [{k: 'z', label: 'Only one', title: 'z'}])"))
        assert pg.locator(".na-type").count() == 0                                         # one group needs no group word
        b.close()


def test_review_round_the_word_stays_with_its_chip_and_the_counts_have_one_definition():
    css = _src("styles/notices.css")
    assert ".na-lead{" in css and "white-space:nowrap" in css.split(".na-lead{", 1)[1].split("}", 1)[0]          # the group word and its first chip never part
    assert ".na-group{display:contents}" not in css
    assert 'class="na-lead"' in _fn(KIT, "noticeArea")
    prev = _src("js/views/previews.js")
    erc = _fn(prev, "ercHTML")
    assert "tone = e.counts.errors ? 'bad' : ''; title" in erc                                              # ERC warnings stay neutral (only a real problem is amber/red)
    assert "tone: 'warn'" in _fn(_src("js/views/bom.js"), "bomPendingNote")                                  # a "Needs you" chip is amber like the others
    idea = _src("js/views/idea.js")
    assert "const ideaTopHTML = () => ideaNotices() +" in idea                                              # the notice area is first under the header
    assert "outWhyWords(held)" not in _src("js/views/checks.js")                                            # DFM points to the gate, it does not repeat it
    # one classifier everywhere: "N to fix · N OK at JLC · N cosmetic" on Layout, Rules and Outputs' readiness row
    assert "to fix" in _fn(prev, "drcSummary") and "OK at JLC" in _fn(prev, "drcSummary")
    assert "to fix" in _src("js/views/outputs.js") and "OK at JLC" in _src("js/views/outputs.js")
    assert "open ${open === 1 ? 'finding' : 'findings'}" in _src("js/views/ledger.js")                       # the Findings count says what it counts


def test_settings_engine_chip_keeps_the_reason_alone_for_a_non_implemented_engine():
    src = _src("js/views/pages.js")
    assert "cur.status !== 'implemented' && cur.reason" in src
    assert "label: own ? cur.reason" in src
    assert "const t = own ? cur.reason :" in src
