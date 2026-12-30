"""24/12, found while the two shipped examples were made in Altium: outputs asked for again met Altium's overwrite box, and accepting cosmetic
findings turned a finished Layout stage into "Fix the board"."""
import pathlib

import pytest
import stages
from altium import bridge


def _outjob(folder, prompt="1"):
    f = folder / "Board.OutJob"
    f.write_text("[PublishSettings]\nOutputBasePath2=Outputs/Documentation\nOutputFileName2=Board_Schematics.pdf\n"
                 f"PromptOverwrite2={prompt}\nOutputBasePath3=Outputs\nOutputFileName3=\n", encoding="latin-1")
    pdf = folder / "Outputs" / "Documentation" / "Board_Schematics.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"old")
    return f, pdf


@pytest.mark.parametrize("prompt,found", [("1", True), ("0", False)])
def test_the_pdf_altium_would_ask_about_is_found(tmp_path, prompt, found):
    f, pdf = _outjob(tmp_path, prompt)
    assert bridge._old_pdfs(f) == ([pdf] if found else [])


def test_no_pdf_yet_is_nothing_to_move(tmp_path):
    f, pdf = _outjob(tmp_path)
    pdf.unlink()
    assert bridge._old_pdfs(f) == []


def _split(monkeypatch, accepted, total, cosmetic):
    import readiness
    by = {c: 0 for c in readiness.CLASSES}
    by["cosmetic"] = cosmetic
    monkeypatch.setattr(readiness, "drc_open", lambda p: {"state": "checked", "total": total, "by_class": by, "not_routed": 0, "accepted": accepted})
    return stages._drc_split("x", {"total": 47})


def test_accepted_findings_are_counted_never_a_fault_again(monkeypatch):
    got = _split(monkeypatch, [{"rule": "Silk", "count": 46, "anyway": False}], 1, 1)
    assert got["accepted"] == 46 and got["fix"] == 0 and got["cosmetic"] == 1


def test_a_reject_passed_with_make_anyway_never_reads_as_done(monkeypatch):
    assert _split(monkeypatch, [{"rule": "Short", "count": 47, "anyway": True}], 0, 0) is None


def test_the_layout_chip_counts_the_accepted_ones_too():
    js = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    assert "+ took === c.total" in js and "!d.accepted.some(a => a.anyway)" in js


# ---------------------------------------------------------------- the two finished examples every install ships

import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402

EX = pathlib.Path(__file__).resolve().parent.parent / "examples"
NAMES = ["Blinker-555", "Regulator-3V3"]



def test_a_fresh_install_gets_exactly_the_two_examples_and_never_overwrites(home):
    import project
    import workspace
    assert sorted(x for x in workspace.init()["created"] if x.startswith("projects/")) == [f"projects/{n}" for n in NAMES]
    notes = project.dir_of(NAMES[0]) / "notes.md"
    notes.write_text("mine", encoding="utf-8")
    assert not [x for x in workspace.init()["created"] if x.startswith("projects/")]
    assert notes.read_text(encoding="utf-8") == "mine"


@pytest.mark.parametrize("name", NAMES)
def test_an_example_is_whole_and_linked_to_its_own_altium_files(home, name):
    import project
    import workspace
    workspace.init()
    link = project.altium_link(name)
    prj, pcb = pathlib.Path(link["project_file"]), pathlib.Path(link["pcb_file"])
    assert prj.is_file() and pcb.is_file() and home in prj.parents
    row = next(p for p in project.list_all() if p["name"] == name)
    assert row["confirmed"] and row["lines"] and row["sheets"] == 1
    d = project.dir_of(name)
    assert (d / "exports" / f"{name}_jlc_order.zip").is_file() and list(prj.parent.rglob("*.GTL")) and list(prj.parent.rglob("*.pdf"))
    left = [f.name for f in d.rglob("*") if f.is_file() and b"@@" in f.read_bytes() and re.search(rb"@@(ALTIUM|PROJECT)", f.read_bytes())]
    assert left == []                                                     # every mark became a real folder
    # the board check on record is of this very PcbDoc
    recs = [json.loads(x) for x in (d / "board-log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert recs[-1]["pcb_sha256"] == hashlib.sha256(pcb.read_bytes()).hexdigest()


@pytest.mark.parametrize("name", NAMES)
def test_the_stages_of_an_example_are_finished_but_the_dfm(home, name):
    import model
    import workspace
    workspace.init()
    got = {s["id"]: s["state"] for s in model.build(name)["stages"]}
    assert {k: v for k, v in got.items() if v not in ("clean", "done")} == {"checks": "not_started"}, [s.get("reason") for s in model.build(name)["stages"]]


@pytest.mark.parametrize("name", NAMES)
def test_an_example_holds_no_private_data(name):
    for f in (EX / name).rglob("*"):
        if f.is_file():
            b = f.read_bytes().replace(b"\x00", b"")
            assert not re.search(rb"Users[\\/]+(?!Public)[A-Za-z]", b), f       # no Windows user name
            assert f.suffix.lower() != ".pdf" or "altium" in f.parts          # no vendor datasheet
    assert not [f for f in (EX / name / "chats").iterdir() if f.name != ".gitkeep"]


def test_paths_packed_on_windows_are_real_paths_on_other_systems():
    import workspace
    js = rb'{"output": "@@ALTIUM_JSON@@\\Outputs\\a b.GTL", "note": "@@PROJECT_JSON@@\\x.txt\nnext \\ line"}'
    got = workspace._own_separators(js, "/")
    assert got == rb'{"output": "@@ALTIUM_JSON@@/Outputs/a b.GTL", "note": "@@PROJECT_JSON@@/x.txt\nnext \\ line"}'
    json.loads(got)
    assert workspace._own_separators(b"@@ALTIUM@@\\Library\\p.PcbLib|1", "/") == b"@@ALTIUM@@/Library/p.PcbLib|1"
    assert workspace._own_separators(js, "\\") == js
