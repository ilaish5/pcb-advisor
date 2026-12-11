"""Confusion batch A (docs/CONFUSION-BACKLOG.md rows 7, 9, 10, 11, 1): source-level and endpoint checks."""
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent


def _t(rel):
    return (REPO / rel).read_text(encoding="utf-8")


def test_row7_server_error_names_a_real_control_and_the_toast_offers_it():
    serve = _t("scripts/serve.py")
    assert "Help > Report a problem" not in serve
    assert "Settings > Save diagnostic report" in serve
    assert "Save diagnostic report" in _t("ui/js/views/pages.js")           # the control it names exists
    core = _t("ui/js/core.js")
    assert "data.internal" in core and "go('settings')" in core               # one click from the notice


# ---- row 9: Sources "Restore" button, same code as `python scripts/sources.py restore` ----
import json
import threading
import urllib.error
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


def _post(base, path, body, project):
    req = urllib.request.Request(f"{base}{path}?project={project}", method="POST",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _sidecar(name):
    import sources
    side = sources.cache() / (name + ".json")
    side.parent.mkdir(parents=True, exist_ok=True)
    side.write_text(json.dumps({"url": "https://v.example/" + name}), encoding="utf-8")


def test_row9_restore_endpoint_refetches_a_missing_shared_document(server, empty, monkeypatch):
    import sources
    _sidecar("gone.pdf")
    got = []
    monkeypatch.setattr(sources, "fetch", lambda url, name=None, **k: got.append((url, name)) or {})
    code, body = _post(server, "/api/sources/restore", {"path": "../../etc"}, empty)       # a path in the body is ignored, never used
    assert code == 200 and "error" not in body
    assert got == [("https://v.example/gone.pdf", "gone.pdf")]
    assert body["restore"] == {"got": 1, "failed": 0, "failures": [], "skipped": []}


def test_row9_restore_endpoint_reports_a_failed_fetch(server, empty, monkeypatch):
    import sources
    _sidecar("bad.pdf")

    def boom(url, name=None, **k):
        raise OSError("offline")
    monkeypatch.setattr(sources, "fetch", boom)
    code, body = _post(server, "/api/sources/restore", {}, empty)
    assert code == 200 and body["restore"]["failed"] == 1 and "bad.pdf" in body["restore"]["failures"][0]


def test_row9_restore_reports_files_uploaded_by_hand(server, empty, monkeypatch):
    import sources
    side = sources.cache() / "mine.pdf.json"
    side.parent.mkdir(parents=True, exist_ok=True)
    side.write_text(json.dumps({"sha256": "x"}), encoding="utf-8")          # no url: it was uploaded by hand
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: pytest.fail("nothing to fetch"))
    code, body = _post(server, "/api/sources/restore", {}, empty)
    assert code == 200 and body["restore"]["got"] == 0 and body["restore"]["skipped"] == ["mine.pdf"]
    pages = _t("ui/js/views/pages.js")
    assert "uploaded by hand" in pages and "x.skipped" in pages


def test_row9_restore_only_covers_this_project_and_the_shared_folder(server, empty, monkeypatch):
    import project as project_mod
    import sources
    other = project_mod.create("other", title="Other")
    for name, folder in (("mine.pdf", sources.folder_of(empty)), ("theirs.pdf", sources.folder_of(other)), ("shared.pdf", sources.cache())):
        pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
        (pathlib.Path(folder) / (name + ".json")).write_text(json.dumps({"url": "https://v.example/" + name}), encoding="utf-8")
    seen = []

    class Resp:
        def read(self):
            return b"%PDF"
    real = urllib.request.urlopen
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=0: (seen.append(req.full_url) or Resp()) if "v.example" in getattr(req, "full_url", "") else real(req, timeout=timeout))
    monkeypatch.setattr(sources, "fetch", lambda url, name=None, **k: seen.append(url) or {})
    code, body = _post(server, "/api/sources/restore", {}, empty)
    assert code == 200 and sorted(seen) == ["https://v.example/mine.pdf", "https://v.example/shared.pdf"]
    assert not (pathlib.Path(sources.folder_of(other)) / "theirs.pdf").exists()


def test_row9_ui_has_a_button_not_a_shell_command():
    pages = _t("ui/js/views/pages.js")
    assert "python scripts/sources.py" not in pages and "src-copy" not in pages
    assert "src-restore" in pages and "/api/sources/restore" in pages


# ---- row 10: Generate OutJob writes into the linked Altium project folder ----
def _link(name, tmp_path):
    import project as project_mod
    folder = tmp_path / "altium"
    folder.mkdir()
    prj = folder / "Board.PrjPcb"
    prj.write_text("[Design]\nVersion=1.0\n", encoding="utf-8")
    project_mod.set_altium_link(name, project_file=str(prj), pcb_file="", outputs_dir="")
    return folder


def test_row10_outjob_goes_into_the_linked_project_folder(server, empty, tmp_path):
    folder = _link(empty, tmp_path)
    code, body = _post(server, "/api/outjob/generate", {}, empty)
    assert code == 200 and body["in_project"] is True
    written = folder / "Board.OutJob"
    assert written.is_file() and body["project_folder"] == str(folder)
    assert "Altium project folder" in body["message"] and "copy" not in body["message"].lower()
    assert not (folder / ".advisor-backup").exists()                         # nothing was there: nothing to back up


def test_row10_a_changed_file_is_backed_up_before_it_is_replaced(server, empty, tmp_path):
    folder = _link(empty, tmp_path)
    (folder / "Board.OutJob").write_text("the student's own OutJob", encoding="utf-8")
    code, body = _post(server, "/api/outjob/generate", {}, empty)
    assert code == 200 and body["in_project"] is True and body["backup"]
    saved = list((folder / ".advisor-backup").rglob("Board.OutJob"))
    assert len(saved) == 1 and saved[0].read_text(encoding="utf-8") == "the student's own OutJob"
    assert "the student's own" not in (folder / "Board.OutJob").read_text(encoding="utf-8")
    code, again = _post(server, "/api/outjob/generate", {}, empty)           # unchanged since we wrote it: no second backup
    assert again["backup"] == ""


def test_row10_a_project_that_lists_an_outjob_is_left_alone(server, empty, tmp_path):
    folder = _link(empty, tmp_path)
    for listed in ("Other.OutJob", "Board.OutJob"):                          # another name, and the one this tool would write
        (folder / "Board.PrjPcb").write_text(f"[Design]\nVersion=1.0\n[Document1]\nDocumentPath={listed}\n", encoding="utf-8")
        (folder / "Board.OutJob").write_text("the student's own OutJob", encoding="utf-8")
        code, body = _post(server, "/api/outjob/generate", {}, empty)
        assert code == 200 and body["in_project"] is False and body["file"].endswith(".OutJob")   # the download stays
        assert listed in body["message"] and "already has an OutJob" in body["message"] and "adds it" not in body["message"]
        assert (folder / "Board.OutJob").read_text(encoding="utf-8") == "the student's own OutJob"
        assert not (folder / ".advisor-backup").exists()
        assert not (folder / "Other.OutJob").exists()


def test_row10_without_a_link_the_download_stays_with_a_way_forward(server, empty):
    code, body = _post(server, "/api/outjob/generate", {}, empty)
    assert code == 200 and body["in_project"] is False and body["file"].endswith(".OutJob")


def test_row11_build_library_says_create_the_project_first_before_any_click():
    bom = _t("ui/js/views/bom.js")
    i = bom.index("function bomLibNote()")
    fn = bom[i:bom.index("\nfunction bomLive", i)]
    pre_click = fn[:fn.index("if (!libNote)")]                              # before the "a build result exists" branch
    assert "Create the Altium project first" in pre_click and "impInfo && !impInfo.linked" in pre_click
    assert "altium-create" in fn
    hdr = bom[bom.index("function bomHeader("):bom.index("function bomLibNote()")]
    assert "Create the Altium project first" in hdr                         # the button's own tooltip says it too
    assert "No Altium project is linked" in _t("scripts/altium/bridge.py")  # the server refusal stays


def _run_pins_js(state):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = _t("ui/js/views/pins.js")
    i = src.index("function pinsOpen_(l)")
    body = src[i:src.index("/* what the Verify toast says")]
    j = src.index("function pinsWaiting()")
    waiting = src[j:src.index("\n", j)]
    prog = ("const esc = s => String(s); const btn = (t, o) => '<button>' + t + '</button>';\n"
            f"let S = {json.dumps(state)};\n{waiting}\n{body}\n"
            "console.log(JSON.stringify([pinsConfirmBtn('a'), pinsConfirmBtn('b'), pinsLater(S.bom[0])]));")
    out = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_row1_no_confirm_button_on_a_part_with_no_wired_pin():
    st = {"bom": [{"key": "a", "refs": ["U1"], "pins_status": "not_checked"}, {"key": "b", "refs": ["U2"], "pins_status": "not_checked"}],
          "pin_decisions": {"waiting": {"groups": [{"lines": ["b"]}], "later": [{"line": "a", "refs": ["U1"]}]}}}
    a, b, later = _run_pins_js(st)
    assert "Confirm pins" not in a and "once a pin is wired" in a             # the dead button is replaced by its reason
    assert "Confirm pins" in b                                                # a wired part keeps the button
    assert later is True


def test_row1_bom_status_text_says_when_it_is_asked_and_the_tag_stays_orange():
    bom = _t("ui/js/views/bom.js")
    assert "pinsLater(l)" in bom and "'Pins not checked'" in bom
    assert "once a pin is wired" in bom


def test_row10_ui_does_not_tell_the_student_to_copy():
    out = _t("ui/js/views/outputs.js")
    assert "Copy it into your Altium project folder" not in out
