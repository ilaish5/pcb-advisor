"""B1 (c) a build after k changed lines resets only those k lines; (a)/F-A the running state and the estimate are held by the server."""
import json
import os

import ops
import partlib
from test_partlib import line, prep, proj  # noqa: F401  (proj is a fixture)


def _entries(project):
    return json.loads((partlib.library_dir(project) / "manifest.json").read_text(encoding="utf-8"))


def test_one_new_line_leaves_every_other_lines_library_record_unchanged(proj, home):
    before = _entries(prep(proj) and proj)
    keys = list(before)
    assert len(keys) >= 8
    log = home / "projects" / proj / "bom-log.jsonl"
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line("C23", value="1u", mpn="CC0603-1U", package="C0603")) + "\n")
    prep(proj)
    after = _entries(proj)
    assert "C23" in after
    changed = [k for k in keys if after.get(k) != before[k]]
    assert changed == [], f"adding C23 reset {len(changed)} of {len(keys)} lines: {changed}"


def test_running_state_survives_a_reload_and_a_restart_reports_interrupted(empty):
    ops.begin(empty, "library")
    v = ops.view(empty)["library"]
    assert v["running"] and not v["interrupted"]                        # a reload reads the same record
    d = json.loads(ops._path(empty).read_text(encoding="utf-8"))
    d["running"]["library"]["pid"] = os.getpid() + 1                    # the server that started it is gone
    ops._path(empty).write_text(json.dumps(d), encoding="utf-8")
    v = ops.view(empty)["library"]
    assert not v["running"] and v["interrupted"]
    ops.begin(empty, "library")
    ops.end(empty, "library", 5, True)
    assert not ops.view(empty)["library"]["running"] and not ops.view(empty)["library"]["interrupted"]


def test_the_stated_time_is_the_p10_p90_of_the_last_runs_and_never_invented(empty):
    assert ops.estimate(empty, "route") is None and ops.say(None) == ""
    for sec in (300, 320, 340, 360, 380, 400, 420, 440, 460, 900):
        ops.end(empty, "route", sec, True)
    ops.end(empty, "route", 5, False)                                    # a failed run is not a duration
    est = ops.estimate(empty, "route")
    assert est["n"] == 10 and 300 <= est["p10"] <= 320 and 440 <= est["p90"] <= 900
    assert "usually 5 min to" in ops.say(est)
    for sec in range(1000, 1025):
        ops.end(empty, "route", sec, True)
    assert ops.estimate(empty, "route")["n"] == 20                       # only the last 20


def test_a_failed_restore_names_each_file_with_the_system_error_and_writes_a_log_entry(empty, tmp_path, monkeypatch):
    import shutil

    import store
    from altium import bridge
    lp = {k: tmp_path / f"lib.{k}" for k in ("schlib", "pcblib", "libpkg", "intlib")}
    lp["d3"] = tmp_path / "d3"
    backup = tmp_path / "bk"
    backup.mkdir()
    for k in ("schlib", "pcblib", "libpkg", "intlib"):
        (backup / f"lib.{k}").write_bytes(b"x")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: None)
    real = shutil.copy2

    def locked(src, dst, **kw):
        if str(dst).endswith(".intlib"):
            raise PermissionError(13, "[WinError 1224] The requested operation cannot be performed on a file with a user-mapped section open")
        return real(src, dst, **kw)
    monkeypatch.setattr(shutil, "copy2", locked)
    note = bridge._restore_library(empty, lp, backup)
    assert "NOT" in note and "lib.intlib" in note and "WinError 1224" in note
    log = [e for e in store.read_jsonl(store.pdir(empty) / "altium-log.jsonl") if e.get("op") == "build-library"]
    assert log and "WinError 1224" in json.dumps(log[-1]["restore_failed"])
