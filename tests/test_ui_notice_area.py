"""ONE notice area for every screen (kit.js noticeArea): ONE line of chips under the page header, on the page's own column (the leading notice,
the last answer, the findings count, "N more"), the details in a panel under the row. Idea, BOM, Schematic, Layout, Rules, Outputs, DFM, Sources and Settings all use it; none of them draws its own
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
    assert 'role="group"' in fn                                                           # the row is a named group
    assert "NA_TYPES" in KIT and all(t in KIT for t in ("problem", "check", "info"))      # the type is kept: headings of the "more" list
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


def test_info_is_not_drawn_as_a_warning():
    bom = _src("js/views/bom.js")
    assert "text: 'Extended fee', tone: ''" in bom                                         # a fee is a fact, not a fault
    pages = _src("js/views/pages.js")
    assert "tag('Shared'" not in pages and "src-group" in pages                            # one group row, not a tag on every shared document


def _kit_page(p):
    chrome = "/opt/pw-browsers/chromium"
    b = p.chromium.launch(**({"executable_path": chrome} if pathlib.Path(chrome).exists() else {}))
    pg = b.new_page(viewport={"width": 1100, "height": 700})
    pg.set_content("<body><div id='view'></div></body>")
    pg.add_script_tag(path=str(UI / "js" / "kit.js"))
    pg.add_style_tag(path=str(UI / "styles" / "notices.css"))
    # the app's click delegate, as core.js onAct runs it
    pg.evaluate("() => { window.nowList = () => [{id: 'bom:proposals'}]; }")       # the header's Now: the proposals
    pg.evaluate("""() => document.addEventListener('click', e => { const b = e.target.closest('[data-act="pv-chip"]'); if (b) naToggle(b); })""")
    return b, pg


def _draw(pg, js):
    pg.evaluate("(js) => { const v = document.getElementById('view'); v.innerHTML = eval(js); }", js)


CROWDED = """[
  {k: 'bom:pend', fact: 'now:bom:proposals', type: 'problem', tone: 'warn', label: '1 proposed change waiting for your approval', title: 'Approve or dismiss what the agent proposed', panel: '<p>box</p>'},
  {k: 'bom:count', type: 'info', tone: '', quiet: true, label: 'R7, C12 are in the BOM but not in the schematic', panel: '<p>counts</p>'},
  {k: 'pins:wait', type: 'problem', tone: 'warn', label: '14 parts wait for your confirmation', title: 'Pins nobody has checked against a datasheet', panel: '<p>pins</p>',
   acts: '<button class="btn pri" data-x="fetch">Fetch datasheets</button><button class="btn line" data-x="accept">Accept all (14) without checking</button>'},
  {k: 'bom:export', type: 'info', label: 'How to install the library in Altium', title: 'The package was exported: the steps to use it', panel: '<p>steps</p>'},
  {k: 'bom:stock', type: 'check', result: true, tone: '', label: 'Stock checked: 30 in stock, 2 short', title: 'Stock checked: 30 in stock, 2 short'},
  {k: 'findings', fact: 'findings', type: 'problem', tone: '', label: '16 open findings', panel: '<p>list</p>'}]"""


def test_the_row_at_rest_is_one_line_with_one_lead_the_result_the_findings_and_n_more():
    """1: at rest ONE line: the one leading notice, the last answer, the grey findings count, a quiet "N more"; no type words, no loose buttons."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b, pg = _kit_page(p)
        except Exception as e:      # no browser installed here
            pytest.skip(str(e))
        _draw(pg, f"noticeArea('bom', {CROWDED})")
        row = pg.evaluate("""() => [...document.querySelectorAll('.pv-status > :not([hidden])')].map(c => c.innerText.trim())""")
        assert row == ["1 proposed change waiting for your approval", "Stock checked: 30 in stock, 2 short", "16 open findings", "3 more"], row
        assert pg.locator(".pv-status .na-lead").count() == 1 and pg.locator(".pv-status .na-findings").count() == 1
        assert pg.locator(".pv-status .btn").count() == 0                                  # no loose action buttons in the line
        assert "Needs you" not in pg.inner_text(".pv-status") and "Good to know" not in pg.inner_text(".pv-status")
        tops = pg.evaluate("() => [...document.querySelectorAll('.pv-status > :not([hidden])')].map(c => Math.round(c.getBoundingClientRect().top))")
        assert len(set(tops)) == 1, tops                                                    # one line
        pg.set_viewport_size({"width": 420, "height": 700})                                 # narrow: still one line, the lead gives way
        pg.wait_for_timeout(150)                                                            # kit.js naFit runs on the resize (ResizeObserver)
        tops = pg.evaluate("() => [...document.querySelectorAll('.pv-status > :not([hidden])')].map(c => Math.round(c.getBoundingClientRect().top))")
        assert len(set(tops)) == 1, tops
        assert pg.evaluate("() => document.querySelector('.pv-status').scrollWidth <= document.querySelector('.pv-status').clientWidth + 1")
        # the leading notice: the worst tone first; a bad one beats a warn
        _draw(pg, """noticeArea('x', [{k: 'a', tone: 'warn', label: 'Warn'}, {k: 'b', tone: '', label: 'Info'}, {k: 'c', tone: 'bad', label: 'Bad', panel: '<p>c</p>'}, {k: 'd', label: 'Tip d'}, {k: 'e', label: 'Tip e'}])""")
        assert pg.inner_text(".pv-status .na-lead") == "Bad"
        # the header's Now item leads when it belongs to this page, whatever the tones
        pg.evaluate("() => { window.nowList = () => [{id: 'p:now'}]; }")
        _draw(pg, """noticeArea('x', [{k: 'c', tone: 'bad', label: 'Bad'}, {k: 'n', fact: 'now:p:now', tone: '', label: 'Do this now', panel: '<p>n</p>'}, {k: 'd', label: 'Tip d'}])""")
        assert pg.inner_text(".pv-status .na-lead") == "Do this now"
        pg.evaluate("() => { delete window.nowList; }")
        # one hidden notice that fits shows itself instead of "1 more"; a quiet one never does
        _draw(pg, """noticeArea('x', [{k: 'a', tone: 'warn', label: 'A warning'}, {k: 'b', label: 'A fact'}])""")      # item 4 (16/12): a warning never leads beside the Now
        assert pg.locator(".pv-status .na-lead").count() == 0 and pg.inner_text(".na-more-btn").strip() == "2 more"
        _draw(pg, """noticeArea('x', [{k: 'a', tone: 'bad', label: 'Fix it'}, {k: 'b', label: 'A short fact'}])""")
        assert pg.locator(".na-more-btn:not([hidden])").count() == 0 and "A short fact" in pg.inner_text(".pv-status")
        _draw(pg, """noticeArea('x', [{k: 'a', tone: 'bad', label: 'Fix it'}, {k: 'b', quiet: true, label: 'Waits', panel: '<p>w</p>'}])""")
        assert pg.inner_text(".na-more-btn").strip() == "1 more"
        b.close()


def test_more_opens_the_rest_as_a_list_each_row_with_its_words_and_its_own_buttons():
    """1d, 2, 6: "N more" opens a list under the row (headings by type), each row its words and its buttons; a row opens its own panel
    inside the list; a second click closes back to the list; every open panel survives a redraw; a link opens a chip inside "more"."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b, pg = _kit_page(p)
        except Exception as e:
            pytest.skip(str(e))
        _draw(pg, f"noticeArea('bom', {CROWDED})")
        more = pg.locator(".na-more-btn")
        assert more.get_attribute("aria-expanded") == "false" and pg.locator(".na-more").is_hidden()
        more.click()
        assert more.get_attribute("aria-expanded") == "true" and pg.locator(".na-more").is_visible()
        assert pg.evaluate("() => [...document.querySelectorAll('.na-more .na-h')].map(h => h.innerText)") == ["Needs you", "Good to know"]
        rows = pg.evaluate("() => [...document.querySelectorAll('.na-more .na-row:not([hidden]) > .pv-chip')].map(c => c.innerText.trim())")
        assert rows == ["14 parts wait for your confirmation", "R7, C12 are in the BOM but not in the schematic", "How to install the library in Altium"], rows
        pins = pg.locator(".na-row", has=pg.locator('[data-k="pins:wait"]'))
        assert pins.locator(".na-row-acts .btn").count() == 2                               # its own buttons, on its row
        assert pins.locator('.btn.pri').inner_text() == "Fetch datasheets"
        pg.click('.na-more [data-act="pv-chip"][data-k="pins:wait"]')                       # its panel opens inside the list
        assert pg.locator("#pvsp-bom-pins-wait").is_visible() and pg.locator(".na-more").is_visible()
        _draw(pg, f"noticeArea('bom', {CROWDED})")                                          # a redraw keeps both open
        assert pg.locator("#pvsp-bom-pins-wait").is_visible() and pg.locator(".na-more-btn").get_attribute("aria-expanded") == "true"
        pg.click('.na-more [data-act="pv-chip"][data-k="pins:wait"]')                       # a second click: back to the list
        assert pg.locator("#pvsp-bom-pins-wait").is_hidden() and pg.locator(".na-more").is_visible()
        pg.click(".na-more-btn")
        assert pg.locator(".na-more").is_hidden()
        pg.evaluate("() => naOpen('bom', 'bom:export')")                                    # a link that leads to a chip inside "more" opens it there
        assert pg.locator("#pvsp-bom-bom-export").is_visible() and pg.locator(".na-more").is_visible()
        pg.click('.pv-status [data-k="bom:pend"]')                                         # a chip of the line: one panel at a time
        assert pg.locator("#pvsp-bom-bom-pend").is_visible() and pg.locator(".na-more").is_hidden()
        b.close()


def test_the_lead_chips_buttons_live_in_its_panel_and_save_alone_stays_in_the_line():
    """2: a chip's acts are drawn in its panel; `keep` (Save in Altium and run again after a refusal) is the one button left beside a chip."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b, pg = _kit_page(p)
        except Exception as e:
            pytest.skip(str(e))
        _draw(pg, """noticeArea('pcb', [{k: 'pins:wait', tone: 'bad', label: 'Pins', panel: '<p>pins</p>', acts: '<button class="btn pri">Fetch datasheets</button>'},
            {k: 'pcb:step', type: 'check', tone: 'bad', label: 'Refused: save the board', panel: '<p>why</p>', keep: '<button class="btn pri" data-act="altium-save-board">Save</button>'},
            {k: 'g', label: 'Go there', acts: '<button class="btn" data-g="1">Go to Layout</button>'}])""")
        assert pg.locator(".pv-status .btn").count() == 1 and pg.locator('.pv-status .pv-chip-acts [data-act="altium-save-board"]').count() == 1
        pg.click('.pv-status [data-k="pins:wait"]')                                         # the pins notice leads: a click opens its panel, the buttons are there
        assert pg.locator("#pvsp-pcb-pins-wait .na-acts .btn.pri").inner_text() == "Fetch datasheets"
        assert pg.locator("#pvsp-pcb-g").count() == 1                                       # a chip with buttons but no panel gets one (its words and the buttons)
        b.close()


def test_a_tooltip_only_says_what_the_label_does_not():
    """5: no title that repeats the label; a title that adds words stays; a label cut by naShort keeps its whole text as the title."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b, pg = _kit_page(p)
        except Exception as e:
            pytest.skip(str(e))
        _draw(pg, """noticeArea('x', [{k: 'a', tone: 'bad', label: '16 open findings', title: '16 open findings', panel: '<p>a</p>'},
            {k: 'b', result: true, label: 'ERC clean', title: 'Electrical rules check: no violations'},
            {k: 'c', label: naShort('A very long sentence that the notice row has to cut because it does not fit in one small chip at all.', 40), title: 'A very long sentence that the notice row has to cut because it does not fit in one small chip at all.'}])""")
        tips = pg.evaluate("() => [...document.querySelectorAll('.pv-status .pv-chip')].map(c => c.getAttribute('title'))")
        assert tips[0] is None and tips[1] == "Electrical rules check: no violations" and tips[2].startswith("A very long sentence"), tips
        b.close()


def test_a_toast_never_pushes_a_runs_answer_out_of_the_line():
    """1b: the answer of a run keeps its place; a later toast then shows as a toast, not as a second answer in the line."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b, pg = _kit_page(p)
        except Exception as e:
            pytest.skip(str(e))
        pg.evaluate("() => { window.$ = s => document.querySelector(s); }")
        _draw(pg, """noticeArea('pcb', [{k: 'pcb:step', type: 'check', result: true, tone: 'ok', label: 'Placed 40 parts', panel: '<p>p</p>'}])""")
        assert pg.evaluate("() => naResult('Saved')") is False
        _draw(pg, """noticeArea('pcb', [{k: 'pcb:x', tone: 'warn', label: 'Fix it'}])""")
        assert pg.evaluate("() => naResult('Saved')") is True and "Saved" in pg.inner_text(".pv-status .na-result")
        b.close()


def test_review_round_the_counts_have_one_definition():
    css = _src("styles/notices.css")
    assert re.search(r"\.pv-status\{[^}]*flex-wrap:nowrap", css)                                           # one line, never wrapped
    assert ".na-group" not in css and "na-type" not in css and "na-type" not in _fn(KIT, "noticeArea")      # no type words in the line
    prev = _src("js/views/previews.js")
    erc = _fn(prev, "ercHTML")
    assert "tone = e.counts.errors ? 'bad' : ''; title" in erc                                              # ERC warnings stay neutral (only a real problem is amber/red)
    assert "tone: 'warn'" in _fn(_src("js/views/bom.js"), "bomPendingNote")                                  # what waits for approval is amber
    idea = _src("js/views/idea.js")
    assert "const ideaTopHTML = () => ideaNotices() +" in idea                                              # the notice area is first under the header
    assert "outWhyWords(held)" not in _src("js/views/checks.js")                                            # DFM points to the gate, it does not repeat it
    # one classifier everywhere: "N to fix · N OK at JLC · N cosmetic" on Layout, Rules and Outputs' readiness row
    assert "to fix" in _fn(prev, "drcSummary") and "OK at JLC" in _fn(prev, "drcSummary")
    assert "to fix" in _src("js/views/outputs.js") and "OK at JLC" in _src("js/views/outputs.js")
    assert "open ${open === 1 ? 'finding' : 'findings'}" in _src("js/views/ledger.js")                       # the Findings count says what it counts


def test_the_bom_count_waits_in_more_while_a_proposal_waits_and_says_the_difference_first():
    """3: the label is the server's short difference; the counts are the panel's; while a BOM proposal waits it is quiet (in "more")."""
    bom = _fn(_src("js/views/bom.js"), "bomCountNote")
    assert "quiet: waits" in bom and "label: c.message" in bom and "c.detail" in bom
    assert "DNP and test points" not in bom
    assert "libLegendHTML()" not in _fn(_src("js/views/bom.js"), "bomTop")                                 # 4: the legend left the row


def test_settings_engine_chip_keeps_the_reason_alone_for_a_non_implemented_engine():
    src = _src("js/views/pages.js")
    assert "cur.status !== 'implemented' && cur.reason" in src
    assert "label: own ? cur.reason" in src
    assert "const t = own ? cur.reason :" in src
