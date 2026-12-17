"""K1: Revoke of one confirmed pin decision is done at once with an Undo that restores the exact record. Real server, frozen project, Chromium."""
import json
import store
import readiness
from test_cloud_s10_three_numbers import frozen, _open_chip  # noqa: F401


def _dec(line):
    return json.loads(json.dumps(store.library_parts("Final-E2E-4L")[line]["pin_decision"]))


def test_revoke_then_undo_restores_the_exact_decision_and_the_gate(frozen):
    base, b, pdir = frozen
    orig = _dec("U2")
    assert orig["status"] == "accepted" and orig["basis"] == "datasheet_page"
    n0 = len(readiness.unchecked_pin_lines("Final-E2E-4L"))
    pg = b.new_page(viewport={"width": 1366, "height": 768})
    pg.goto(f"{base}/?project=Final-E2E-4L")
    pg.click('[data-nav="outputs"]')
    pg.wait_for_timeout(2500)
    _open_chip(pg, "out:risks").locator("li", has_text="LSM6DSOTR").get_by_role("button", name="Revoke").click()       # the pin decisions chip (f8027498)
    pg.wait_for_selector("#toast button", timeout=5000)
    assert "Undo" in pg.inner_text("#toast")                                  # the toast offers it
    assert _dec("U2")["status"] == "revoked" and len(readiness.unchecked_pin_lines("Final-E2E-4L")) == n0 + 1
    pg.click("#toast button")
    # R-#3 (kit.js naResult): a plain result stays in the page's notice line as its answer chip, it is not a toast
    pg.wait_for_function("[...document.querySelectorAll('#view .pv-status .na-result, #toast:not([hidden])')].some(e => /restored/.test(e.innerText))", timeout=5000)
    assert _dec("U2") == orig                                                  # same basis, reason, evidence, timestamp
    assert len(readiness.unchecked_pin_lines("Final-E2E-4L")) == n0
    pg.close()


def test_restore_refuses_a_record_that_is_not_the_revoked_one(frozen):
    base, b, pdir = frozen
    import urllib.request
    def post(path, body):
        r = urllib.request.Request(f"{base}{path}?project=Final-E2E-4L", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(r) as x:
                return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, {}
    orig = _dec("U2")
    code, res = post("/api/pins/revoke", {"line": "U2"})
    assert code == 200 and res["changed"] and res["previous"]["decision"] == orig
    fake = {"decision": {**orig, "reason": "something else"}, "pins_accepted": False}
    assert post("/api/pins/restore", {"line": "U2", "previous": fake})[0] == 409
    assert _dec("U2")["status"] == "revoked"
    assert post("/api/pins/restore", {"line": "U2", "previous": res["previous"]})[1]["changed"] is True
    assert _dec("U2") == orig
