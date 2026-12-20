"""Live 20/12: on the DFM page the status said "Next: DFM". A stage whose next only points at another page says that page's own step."""
import stages


def _st(sid, state, nxt=None, reason=""):
    s = stages._stage(sid, state, reason)
    if nxt:
        s["next"] = nxt
    return s


def _clean(sid):
    return _st(sid, "clean")


def test_a_bare_pointer_says_the_target_pages_own_step():
    outs = _st("outputs", "issues", {"label": "Next: DFM", "act": "go:checks"}, "7 files, 1 to review")
    checks = _st("checks", "not_started", {"label": "Add a DFM report", "act": "go:checks"}, "No reports yet")
    now = stages.derive_now({}, [_clean(s) for s in ("idea", "bom", "sch", "pcb", "rules")] + [outs, checks])
    assert all(n["what"] != "Next: DFM" for n in now)
    assert any(n["what"] == "Add a DFM report" and n["page"] == "checks" for n in now)


def test_a_pointer_to_a_page_with_no_step_of_its_own_says_go_to():
    outs = _st("outputs", "issues", {"label": "Next: DFM", "act": "go:checks"}, "7 files, 1 to review")
    now = stages.derive_now({}, [_clean(s) for s in ("idea", "bom", "sch", "pcb", "rules")] + [outs, _clean("checks")])
    assert any(n["what"] == "Go to DFM" for n in now) and all(not n["what"].startswith("Next: DFM") for n in now)


def test_resize_then_place_shows_the_resizes_stages_on_the_step_card(empty, monkeypatch):
    """Live 20/12: "Place all parts again" after a resize showed only "Starting" while the resize ran. The step's run record now
    holds the resize with its stage text from the first moment."""
    import serve
    seen = {}
    monkeypatch.setattr(serve, "altium_start", lambda p: (serve.STEP_LOCK.acquire(), "")[1])

    def fake_resize(proj, br, data):
        serve._run_progress(proj, {"text": "Resizing the board in Altium... (step 2 of 3)"})     # what the bridge's stage report does
        run = serve.STEP_RUNS.get(proj) or {}
        seen.update(step=run.get("step"), running=run.get("running"), keys=[s["key"] for s in run.get("steps", [])],
                    text=(run.get("progress") or {}).get("text", ""))
        return {"ok": True, "backup": "", "old_box": [0, 0, 25, 20]}
    monkeypatch.setattr(serve, "resize_board", fake_resize)
    monkeypatch.setattr(serve, "_run_step", lambda *a, **k: (200, {}))
    monkeypatch.setattr(serve, "_record_board", lambda *a, **k: None)
    serve.run_step_button(empty, "s", "place", {}, resize={"width": 30, "height": 25})
    assert seen["step"] == "place" and seen["running"] is True and seen["keys"] == ["altium.resize_outline"]
    assert seen["text"].startswith("Resizing the board in Altium")
    assert not serve.STEP_LOCK.locked()


def test_a_failed_resize_before_place_ends_its_record(empty, monkeypatch):
    import serve
    from altium import bridge
    monkeypatch.setattr(serve, "altium_start", lambda p: (serve.STEP_LOCK.acquire(), "")[1])

    def boom(proj, br, data):
        raise bridge.BridgeError("Save the board in Altium first")
    monkeypatch.setattr(serve, "resize_board", boom)
    code, body, _ = serve.run_step_button(empty, "s", "place", {}, resize={"width": 30, "height": 25})
    assert code == 409 and "Save the board" in body["error"]
    assert not (serve.STEP_RUNS.get(empty) or {}).get("running") and not serve.STEP_LOCK.locked()
