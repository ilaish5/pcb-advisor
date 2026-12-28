"""K7: on a new project with no parts, Check stock and Build library are disabled, do nothing when clicked, and say why. Real server, Chromium."""
import os
import threading
import pytest

CHROME = "/opt/pw-browsers/chromium"


@pytest.mark.parametrize("size", [(1366, 768), (1024, 700)])
def test_empty_bom_buttons_are_disabled_do_nothing_and_say_why(tmp_path, monkeypatch, size):
    pw = pytest.importorskip("playwright.sync_api")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium")
    monkeypatch.setenv("PCB_ADVISOR_HOME", str(tmp_path))
    monkeypatch.setenv("PCB_ADVISOR_CONFIG", str(tmp_path / "config.json"))
    import workspace
    workspace.load(reload=True)
    import project as pm
    pm.create("S12 Empty")
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    h = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=h.serve_forever, daemon=True).start()
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        pg = b.new_page(viewport={"width": size[0], "height": size[1]})
        posts = []
        pg.on("request", lambda r: posts.append(r.url) if r.method == "POST" and "/api/log/" not in r.url else None)
        pg.goto(f"http://127.0.0.1:{h.server_address[1]}/?project=S12-Empty")
        pg.click('[data-nav="bom"]')
        pg.wait_for_timeout(1500)
        for name in ("Check stock", "Build library"):
            e = pg.get_by_role("button", name=name).first
            assert e.get_attribute("aria-disabled") == "true"
            assert "no parts" in e.get_attribute("title")                     # the reason, not what it would do
            e.click(force=True)
        pg.wait_for_timeout(600)
        assert posts == []                                                     # nothing was started
        b.close()
    h.shutdown()
