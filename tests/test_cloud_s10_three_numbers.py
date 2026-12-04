"""N1 / N2 / N3 against the frozen oracle's three rules, re-implemented here (nothing imported from tests/acceptance):
  Unverified parts (N) on the DFM page  = lines with no student decision, no valid datasheet evidence record and not an unpolarised
                                          2-terminal passive (ACCEPTANCE W14);
  Accepted risks (N) on the Outputs page = lines whose pin decision has a basis other than datasheet_page;
  N nets on the Schematic page           = distinct non-empty net strings on the pins of every sheet file.
The frozen project is served by a real server and read in Chromium; skipped where either is absent."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FROZEN = ROOT / "local" / "acceptance-fixtures" / "final-e2e-4l-1127" / "project"
CHROME = "/opt/pw-browsers/chromium"
PASSIVE = re.compile(r"^(R|C|L|FB)\d", re.I)
POLARISED = re.compile(r"electrolytic|tantalum|polari[sz]ed|\bE-?cap\b", re.I)


def _evidence_ok(line, pdir):
    ev = line.get("pins_evidence") or line.get("evidence")
    ev = ev[0] if isinstance(ev, list) and ev else ev
    if not isinstance(ev, dict):
        return False
    f = pdir / "sources" / str(ev.get("doc") or ev.get("datasheet") or line.get("datasheet") or "\0")
    if not f.is_file() or ev.get("sha256") != hashlib.sha256(f.read_bytes()).hexdigest() or not isinstance(ev.get("page"), int):
        return False
    n, sym = ev.get("pins_compared"), ev.get("symbol_pins")
    return isinstance(n, int) and isinstance(sym, int) and n == sym and n >= 1


def _oracle_not_checked(pdir):
    out = set()
    for ln in json.loads((pdir / "bom.json").read_text(encoding="utf-8")):
        dec = ln.get("pin_decision")
        if isinstance(dec, dict) and dec.get("basis"):
            continue
        if _evidence_ok(ln, pdir):
            continue
        refs = ln.get("refs") or [ln.get("key", "")]
        text = " ".join(str(ln.get(k) or "") for k in ("value", "mpn", "description", "role", "footprint", "package"))
        if refs and all(PASSIVE.match(str(r)) for r in refs) and not POLARISED.search(text):
            continue
        out.add(ln["key"])
    return out


def _oracle_risks(pdir):
    return {ln["key"] for ln in json.loads((pdir / "bom.json").read_text(encoding="utf-8"))
            if isinstance(ln.get("pin_decision"), dict) and ln["pin_decision"].get("basis") not in (None, "", "datasheet_page")}


def _oracle_nets(pdir):
    nets = set()
    for f in (pdir / "netlist").glob("*.json"):
        for p in json.loads(f.read_text(encoding="utf-8")).get("parts", []):
            nets |= {pn.get("net") for pn in p.get("pins", []) if pn.get("net")}
    return len(nets)


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    if not FROZEN.exists():
        pytest.skip("frozen project absent: run tests/acceptance/fetch_fixture.py")
    pw = pytest.importorskip("playwright.sync_api", reason="python playwright is not installed")
    if not os.path.exists(CHROME):
        pytest.skip("no Chromium at " + CHROME)
    home = tmp_path / "home"
    shutil.copytree(FROZEN, home / "projects" / "Final-E2E-4L")
    monkeypatch.setenv("PCB_ADVISOR_HOME", str(home))
    monkeypatch.setenv("PCB_ADVISOR_CONFIG", str(home / "config.json"))
    import workspace
    workspace.load(reload=True)
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield f"http://127.0.0.1:{httpd.server_address[1]}", b, home / "projects" / "Final-E2E-4L"
        b.close()
    httpd.shutdown()
    httpd.server_close()


def _page_text(base, b, nav, w=1366, h=768):
    pg = b.new_page(viewport={"width": w, "height": h})
    pg.goto(f"{base}/?project=Final-E2E-4L")
    pg.wait_for_selector(f'[data-nav="{nav}"]')
    pg.click(f'[data-nav="{nav}"]')
    pg.wait_for_timeout(2500)
    t = pg.inner_text("main") if pg.query_selector("main") else pg.inner_text("body")
    pg.close()
    return t


def test_unverified_parts_on_the_dfm_page_is_the_oracles_count_and_the_gate_agrees(frozen):
    base, b, pdir = frozen
    want = _oracle_not_checked(pdir)
    assert want, "the frozen project must have parts to check"
    n = int(re.search(r"Unverified parts \((\d+)\)", _page_text(base, b, "checks")).group(1))
    import readiness
    import store
    assert n == len(want) == 10                                                            # lines, as the oracle counts them
    assert set(readiness.unchecked_pin_lines("Final-E2E-4L")) == want                       # the gate reads the same set
    assert {r["line"] for r in store.pins_to_resolve("Final-E2E-4L")} == want               # and so does the list


def test_accepted_risks_on_the_outputs_page_is_the_oracles_count(frozen):
    base, b, pdir = frozen
    n = int(re.search(r"Accepted risks\s*\((\d+)\)", _page_text(base, b, "outputs")).group(1))
    assert n == len(_oracle_risks(pdir)) == 3


def test_nets_on_the_schematic_page_is_the_oracles_count(frozen):
    base, b, pdir = frozen
    n = int(re.search(r"(\d+)\s+nets?\b", _page_text(base, b, "sch")).group(1))
    assert n == _oracle_nets(pdir) == 40


def test_a_part_that_cannot_be_decided_yet_is_listed_with_its_reason_and_no_control(frozen):
    base, b, pdir = frozen
    import store
    store.propose_bom("Final-E2E-4L", "U99", {"mpn": "QRST9999", "refs": ["U99"]}, new=True)      # a part on no sheet
    store.decide("Final-E2E-4L", store.proposals("Final-E2E-4L")[-1]["id"], "approved")
    t = _page_text(base, b, "checks")
    assert re.search(r"Unverified parts \((\d+)\)", t).group(1) == "11"                      # the gate counts it
    assert "not on a sheet yet" in t and "1 is not on a sheet or not wired yet" in t
    pg = b.new_page(viewport={"width": 1366, "height": 768})
    pg.goto(f"{base}/?project=Final-E2E-4L")
    pg.click('[data-nav="checks"]')
    pg.wait_for_timeout(2500)
    row = pg.locator("li.unv-row", has_text="U99")
    assert row.count() == 1 and row.locator("button").count() == 0                           # reason, no accept control
    assert "Confirm all (10)" in pg.inner_text("body")                                        # K = what it will settle
    pg.close()
