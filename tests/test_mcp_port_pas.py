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
    assert re.search(r"'PCBSAVE'\) then\s+begin\s+AnalyzeTouched;\s+SaveByPath", CODE) and "B.AnalyzeNet(N);" in CODE
    assert "if (not Failed) then AnalyzeTouched;" in CODE[CODE.index("procedure Run;"):]
    assert CODE.index("function NetOf(") < CODE.index("procedure AnalyzeTouched;") < CODE.index("procedure Dispatch")
