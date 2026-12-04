"""Cloud round 4/12, stream 11: a failure is said plainly, in the page, and it stays long enough to read (N6, N5, N9, W4, W8, N7).
Real server, real route, real Chromium (skipped where there is none)."""
import json
import os
import pathlib
import sys
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
CHROME = "/opt/pw-browsers/chromium"
VIEWPORTS = [(1366, 768), (1024, 700)]
HEBREW = "הבדיקה נכשלה: החיבור נדחה"


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    monkeypatch.setattr(serve, "recheck_async", lambda project, key: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def browser():
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


def _open(browser, server, project, w=1366, h=768, page=None):
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project={project}")
    pg.wait_for_selector("#nav [data-nav]")
    if page:
        pg.click(f'[data-nav="{page}"]')
    return pg


# ------------------------------------------------------------------ N6 (P0-4): one way to show a failure
RAW = "Network error: [Errno 111] Connection refused"


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_n6_a_failure_has_a_bold_title_one_sentence_and_the_raw_text_behind_details(server, empty, browser, w, h):
    pg = _open(browser, server, "empty", w, h)
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'Stock was not checked'})", [RAW])
    t = pg.locator("#toast")
    assert t.is_visible()
    title = t.locator(".toast-title")
    assert title.inner_text() == "Stock was not checked"
    assert int(title.evaluate("e => getComputedStyle(e).fontWeight")) >= 600
    shown = t.inner_text()                      # what the student sees first: Details is closed
    assert "Errno" not in shown and "Network error" not in shown
    assert "Check that it is running" in shown       # what to do next, in words
    assert t.locator("details").get_attribute("open") is None
    t.locator("summary").click()
    assert RAW in t.locator(".toast-raw").inner_text()        # word for word
    assert t.evaluate("e => e.getBoundingClientRect().bottom <= innerHeight && e.getBoundingClientRect().left >= 0")


@pytest.mark.parametrize("raw, words", [
    ("[Errno 111] Connection refused", "did not answer"),
    ("The read operation timed out", "too long"),
    ("<urlopen error [Errno -2] Name or service not known>", "address could not be found"),
    ("HTTP Error 503: Service Unavailable", "error"),
    ("[WinError 32] The process cannot access the file because it is being used by another process: 'C:\\\\p\\\\x.IntLib'", "in use"),
    ("Traceback (most recent call last): File \"a.py\", line 3", "Something went wrong"),
])
def test_n6_a_raw_error_is_never_the_visible_sentence(server, empty, browser, raw, words):
    pg = _open(browser, server, "empty")
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'The library was not built'})", [raw])
    shown = pg.locator("#toast").inner_text()
    for bad in ("Errno", "WinError", "Traceback", ".py", "C:\\", "HTTP Error"):
        assert bad not in shown, shown
    assert words in shown
    pg.locator("#toast summary").click()
    assert raw in pg.locator("#toast .toast-raw").inner_text()


def test_n6_the_failure_stays_past_15_s_until_dismissed_and_a_short_success_does_not_cover_it(server, empty, browser):
    pg = _open(browser, server, "empty")
    pg.evaluate("toast('Could not archive the project', null, {bad: true})")
    pg.evaluate("toast('Copied')")                       # a success toast does not wipe a failure
    pg.wait_for_timeout(16000)
    assert pg.locator("#toast").is_visible() and "Could not archive the project" in pg.locator("#toast").inner_text()
    pg.locator("#toast .toast-x").click()
    assert not pg.locator("#toast").is_visible()
    pg.evaluate("toast('Copied')")                       # and a success still goes by itself
    assert pg.locator("#toast").is_visible() and "toast-title" not in pg.locator("#toast").inner_html()


def test_n6_a_failed_server_route_reaches_the_student_as_a_titled_failure(server, empty, browser):
    """The real route: an unsupported rule kind. The server's own error is the text behind Details."""
    pg = _open(browser, server, "empty")
    pg.evaluate("api('/api/rules/extra', {name: 'R1', kind: 'KindZq', scope1: 'All', scope2: 'All', values: {}}).catch(() => {})")
    pg.wait_for_selector("#toast .toast-title")
    t = pg.locator("#toast")
    assert t.locator(".toast-title").inner_text() == "The rule was not saved"
    pg.locator("#toast summary").click()
    assert "KindZq" in t.locator(".toast-raw").inner_text() or "kind" in t.locator(".toast-raw").inner_text().lower()


def test_n6_a_hebrew_failure_is_laid_out_right_to_left_and_not_clipped(server, empty, browser):
    pg = _open(browser, server, "empty")
    pg.evaluate("([m]) => toast(m, null, {bad: true, title: 'הספרייה לא נבנתה'})", [HEBREW])
    t = pg.locator("#toast")
    assert t.locator(".toast-title").evaluate("e => getComputedStyle(e).direction") == "rtl"
    box = t.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 1366
    t.locator("summary").click()
    assert HEBREW in t.locator(".toast-raw").inner_text()
