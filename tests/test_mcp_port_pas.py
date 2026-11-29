"""Contracts of AdvisorBridge.pas for the altium-mcp ports (item 2): read from the source, Altium is not run."""
import pathlib
import re

PAS = (pathlib.Path(__file__).resolve().parents[1] / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="ascii")
CODE = re.sub(r"\{[^}]*\}", "", PAS)


def test_every_preprocess_has_its_postprocess_in_a_finally():
    pres = [m.end() for m in re.finditer(r"PCBServer\.PreProcess;", CODE)]
    assert len(pres) >= 11 and CODE.count("PCBServer.PostProcess") == len(pres)
    for at in pres:
        assert re.match(r"\s*try\b", CODE[at:])
        block = CODE[at:CODE.index("PCBServer.PostProcess", at)]
        assert block.rstrip().endswith("finally") and not re.search(r"\bExit\b", block)


def test_run_reports_an_escaped_error_and_refocuses_the_design_project():
    run = CODE[CODE.index("procedure Run;"):]
    assert "EnsureDesignProjectFocused;" in run and re.search(r"except\s+Say\('ERR script exception", run) and "ExceptionMessage" in run
    assert CODE.index("procedure EnsureDesignProjectFocused;") < CODE.index("procedure Run;")
    body = CODE[CODE.index("procedure EnsureDesignProjectFocused;"):CODE.index("procedure Run;")]
    assert "'.PRJSCR'" in body and "OpenDocument" not in body       # only a stuck script project is left, and nothing is opened


def test_scripted_copper_updates_the_ratsnest_before_the_save_and_at_the_end():
    for proc in ("procedure PcbTrack(", "procedure PcbVia(", "procedure PcbPoly("):
        body = CODE[CODE.index(proc):]
        assert "Touch(Path, NetName);" in body[:body.index("PCBServer.PostProcess")]
    assert re.search(r"'PCBSAVE'\) then\s+begin\s+AnalyzeTouched;\s+SaveByPath", CODE) and "if (N <> nil) then B.AnalyzeNet(N);" in CODE
    assert "if (not Failed) then AnalyzeTouched;" in CODE[CODE.index("procedure Run;"):]
    assert CODE.index("function NetOf(") < CODE.index("procedure AnalyzeTouched;") < CODE.index("procedure Dispatch")


def test_a_moved_designator_keeps_its_place_and_its_stroke_cache_is_rebuilt_after_the_undo_group():
    body = CODE[CODE.index("procedure PcbPlace("):CODE.index("procedure PcbPadNet(")]
    assert "C.NameAutoPosition := eAutoPos_Manual;" in body
    assert body.index("PCBServer.PostProcess;") < body.index("Txt.SetState_XSizeYSize;") < body.index("Txt.GraphicallyInvalidate;")


def test_open_documents_are_found_whatever_the_spelling_before_anything_is_opened():
    assert CODE.index("function OpenDocOf(") < CODE.index("procedure SaveByPath(")
    after = CODE[CODE.index("procedure SaveByPath("):]
    assert "Client.GetDocumentByPath(" not in after
    for opener in ("Client.OpenDocument('PCB', Path)", "Client.OpenDocument('SCH', Path)"):
        assert "OpenDocOf(Path)" in CODE[CODE.index(opener) - 120:CODE.index(opener)]


def test_the_global_lists_are_made_by_run_and_never_tested_against_nil():
    # seen live: `Touched <> nil` was true before anything was assigned, and the run stopped in the debugger on its first step
    run = CODE[CODE.index("procedure Run;"):]
    assert "Touched := TStringList.Create;" in run[:run.index("Say('START')")]
    assert "Touched = nil" not in CODE and "Touched <> nil" not in CODE
