"""UX sign-off round 5/12, fixer F-ui: page text must match the real state. Real server, real Chromium (skipped where there is none)."""
import json
import os
import threading
import urllib.request

import pytest

CHROME = "/opt/pw-browsers/chromium"
VIEWPORTS = [(1366, 768), (1024, 700)]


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


def _open(browser, server, project, page, size=(1366, 768)):
    pg = browser.new_page(viewport={"width": size[0], "height": size[1]})
    pg.goto(f"{server}/?project={project}&page={page}")
    pg.wait_for_selector("#nav .nitem")
    return pg


def _text(pg, sel):
    pg.wait_for_selector(sel)
    pg.wait_for_timeout(800)
    return pg.inner_text(sel)


# ---------------------------------------------------------------- X5
def test_x5_outputs_never_says_requirements_are_met_when_the_board_was_not_measured(server, empty, browser):
    pg = _open(browser, server, "empty", "outputs")
    card = _text(pg, "section.out-ready")
    assert "is met" not in card and "are met" not in card and "every confirmed requirement" not in card
    assert "requirement" in card.lower()            # the line is still there (the acceptance oracle looks for "condition|requirement")
    pg.close()


def test_x5_the_server_says_how_many_requirements_there_are(empty):
    import readiness
    assert readiness.summary(empty)["requirement_total"] == 0
