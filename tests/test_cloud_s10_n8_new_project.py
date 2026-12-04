"""Cloud round 4/12, stream 10: N8 (New project reachable in one click).
Real server, real Chromium (skipped where there is none)."""
import json
import os
import pathlib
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
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed: run `.venv/bin/pip install playwright`")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


def _state(server, project):
    with urllib.request.urlopen(f"{server}/api/state?project={project}", timeout=20) as r:
        return json.loads(r.read())


def _sheet(empty, sheet_id, nets):
    import store
    parts = [{"ref": f"U{i + 1}", "section": "A", "pins": [{"num": "1", "name": "P1", "net": n}, {"num": "2", "name": "P2", "net": "GND"}]}
             for i, n in enumerate(nets)]
    store.write_sheet(empty, sheet_id, {"sections": [{"id": "A", "title": "T"}], "parts": parts})


@pytest.mark.parametrize("w,h", VIEWPORTS)
def test_n8_new_project_is_one_click_away_with_48_projects(server, home, empty, browser, w, h):
    import project
    for i in range(47):
        project.create(f"Proj-{i:02d}", title=f"Proj-{i:02d}")
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project=empty")
    pg.wait_for_selector('[data-nav="proj"]')
    pg.click('[data-nav="proj"]')
    btn = pg.locator('button[data-act="newproj"]')
    btn.wait_for(state="visible")
    box = btn.bounding_box()
    assert box and 0 <= box["y"] and box["y"] + box["height"] <= h            # inside the window, no scrolling of the list needed
    assert pg.locator("button[data-proj]").count() >= 48                     # the whole list is still there
    btn.click()                                                              # one click does something
    pg.wait_for_selector('[role="dialog"], dialog, .modal, [data-modal]', timeout=5000)
    pg.close()
