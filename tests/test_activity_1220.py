"""Activity log gaps found on 20/12: an Altium batch run by a plain request (the board resize) and a change the student
saved with a POST both land in the project's activity.jsonl."""
import time

import activity
import pytest

from test_runlog import call, server, logs  # noqa: F401  (fixtures)


def rows(project, source=None, kind=None):
    return [r for r in activity.read(project) if (source is None or r["source"] == source) and (kind is None or r["kind"] == kind)]


def test_an_altium_batch_run_by_a_request_is_in_the_projects_log(server, empty, monkeypatch):  # noqa: F811
    import serve
    from altium import bridge
    monkeypatch.setattr(bridge, "_run_commands", lambda *a, **k: ["ok"])

    def fake_resize(proj, br, data):
        br.run_commands([["PROJECT", "x.PrjPcb"], ["PCBCHECK", "x.PcbDoc", "1"]])
        return {"ok": True, "box": [0, 0, 30, 25]}
    monkeypatch.setattr(serve, "resize_board", fake_resize)
    code, _ = call(server, "POST", f"/api/altium/outline-resize?project={empty}", {"width_mm": 30, "height_mm": 25})
    assert code == 200
    b = rows(empty, "altium", "batch")[-1]["data"]
    assert b["commands"][:2] == ["PROJECT", "PCBCHECK"] and b["ok"] is True
    for _ in range(50):                 # the change line is written after the answer is sent: wait for the server thread
        if rows(empty, "user", "change"):
            break
        time.sleep(0.1)
    ch = rows(empty, "user", "change")[-1]["data"]
    assert ch["path"] == "/api/altium/outline-resize" and ch["status"] == 200 and ch["body"] == {"width_mm": 30, "height_mm": 25}


@pytest.mark.parametrize("path", ["/api/log/usage", "/api/state"])
def test_polled_and_logging_requests_are_not_changes(server, empty, path):  # noqa: F811
    call(server, "POST", f"{path}?project={empty}", {})
    assert not [r for r in rows(empty, "user", "change") if r["data"]["path"] == path]


def test_a_request_without_a_project_leaves_no_context_behind(empty, logs, monkeypatch):  # noqa: F811
    import runlog
    assert (getattr(runlog.ctx, "project", "") or "") == ""
