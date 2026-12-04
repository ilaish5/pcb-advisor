"""Cloud round 4/12, stream 3c: B1 (a part swap marks only what rests on that part), R3 (size label), B4 (card checks after the datasheet).
Real server over HTTP, real project files."""
import json
import threading
import urllib.request

import pytest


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


def _post(server, project, path, data=None):
    req = urllib.request.Request(f"{server}{path}?project={project}", data=json.dumps(data or {}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _get(server, project, path):
    with urllib.request.urlopen(f"{server}{path}{'&' if '?' in path else '?'}project={project}", timeout=20) as r:
        return json.loads(r.read())


def _it(topic, text, **kw):
    return {"topic": topic, "text": text, "by": "agent", "status": "confirmed", "assumed": False, "ts": 1, **kw}


# ------------------------------------------------------------------ B1
def test_b1_a_swap_marks_only_what_rests_on_the_part(server, empty):
    import store
    store.propose_bom(empty, "U2", {"mpn": "STM32L476RGT6", "value": "STM32L476RGT6", "refs": ["U2"], "role": "MCU"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    items = [_it("Power input", "Powered from a USB-C connector, 5 V in"),
             _it("Reset button", "A push button resets the board"),
             _it("Enclosure", "Fits a 40x30 mm board; can mount with M3 screws"),
             _it("Status LED", "One green LED, resistor sized for 2 mA current"),
             _it("DFU", "Flash over USB DFU via BOOT0 of the STM32L476RGT6"),
             _it("Boot", "The MCU boots from internal flash with no strap pins")]
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": items, "blocks": [], "links": [], "confirmed": True}))
    _post(server, empty, "/api/bom/propose", {"line": "U2", "changes": {"mpn": "STM32F411CEU6"}})
    pid = store.proposals(empty)[-1]["id"]
    _post(server, empty, "/api/proposal", {"id": pid, "decision": "approved"})
    got = {i["topic"]: i for i in store.load_idea_working(empty)["agreed"]}
    for t in ("Power input", "Reset button", "Enclosure", "Status LED"):
        assert got[t]["status"] == "confirmed" and not got[t].get("unverified_reason"), t
    assert got["DFU"]["status"] == "unverified" and "names STM32L476RGT6" in got["DFU"]["unverified_reason"]
    assert got["Boot"]["status"] == "unverified" and "MCU" in got["Boot"]["unverified_reason"]
