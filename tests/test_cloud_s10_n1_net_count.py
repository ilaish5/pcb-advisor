"""Cloud round 4/12, stream 10: N1 (the number of nets on the Schematic page).
Real server, real Chromium (skipped where there is none)."""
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
def test_n1_the_schematic_header_names_the_number_of_nets(server, empty, browser, w, h):
    _sheet(empty, "01", ["+3V3", "SDA", "NC"])
    _sheet(empty, "02", ["+3V3", "SCL"])                   # GND, +3V3, SDA, SCL, NC: five distinct net names (NC is one the netlist holds)
    assert _state(server, "empty")["net_count"] == 5 and _state(server, "empty")["net_has_nc"] is True
    pg = browser.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{server}/?project=empty")
    pg.wait_for_selector('[data-nav="sch"]')
    pg.click('[data-nav="sch"]')
    pg.wait_for_selector('[data-pv="sch"]')
    head = pg.inner_text('[data-pv="sch"]')
    assert "2 sheets" in head and "5 nets" in head and "one is the no-connect name NC" in head
    pg.close()


def test_n1_no_netlist_shows_no_net_count(server, empty):
    assert _state(server, "empty")["net_count"] is None


def test_n1_the_count_is_the_distinct_net_names(empty):
    import store
    assert store.net_count(empty) is None
    _sheet(empty, "01", ["A", "A", "NC", "B"])
    assert store.net_count(empty) == 4                      # A, B, NC and GND
