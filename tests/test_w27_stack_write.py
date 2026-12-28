"""W27: the JLC04161H-7628 stack written into a 4 layer PcbDoc (pcbdoc.set_stack) and ensure_stack. The fixture is a blank board the tool's
STACK command made (Altium default values). The check of the written file reads Board6 with its own small parser, not with the writer's."""
import hashlib
import pathlib
import random
import re
import shutil
import struct

import olefile
import pytest

import stack_check
from altium import bridge, pcbdoc

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "altium"
FRESH, TWO = FIX / "fresh-4layer.PcbDoc", FIX / "finished-board.PcbDoc"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def board6(p):
    with olefile.OleFileIO(str(p)) as o:
        d = o.openstream(["Board6", "Data"]).read()
    assert struct.unpack("<I", d[:4])[0] == len(d) - 4
    return dict(x.split("=", 1) for x in re.split(r"[|\r]", d[4:-1].decode("latin-1")) if "=" in x)


def v9(p):
    rec = board6(p)
    return [(rec.get(f"V9_STACK_LAYER{n}_DIELHEIGHT"), rec.get(f"V9_STACK_LAYER{n}_DIELCONST")) for n in (4, 6, 8)]


@pytest.fixture
def board(tmp_path):
    p = tmp_path / "B.PcbDoc"
    shutil.copy(FRESH, p)
    return p


def container_ok(p):
    """Every sector of the file is in at most one chain and every stream reads back at its stated size."""
    with olefile.OleFileIO(str(p)) as o:
        seen = set()
        for entry in o.listdir():
            sid = o._find(entry)
            e = o.direntries[sid]
            assert len(o.openstream(entry).read()) == e.size
            if e.size >= o.minisectorcutoff:
                s = e.isectStart
                while s < 0xFFFFFFFA:
                    assert s not in seen
                    seen.add(s)
                    s = o.fat[s]


def test_write_gives_the_jlc_values_in_every_family_and_nothing_else_changes(board):
    with olefile.OleFileIO(str(board)) as o:
        before = {"/".join(e): o.openstream(e).read() for e in o.listdir()}
    assert pcbdoc.stack_is_altium_default(pcbdoc.read_stack(board))
    assert pcbdoc.set_stack(board, pcbdoc.stack_profile()) > 0
    with olefile.OleFileIO(str(board)) as o:
        after = {"/".join(e): o.openstream(e).read() for e in o.listdir()}
    assert [k for k in before if before[k] != after[k]] == ["Board6/Data"]
    assert v9(board) == [("8.2835mil", "4.400"), ("41.9291mil", "4.600"), ("8.2835mil", "4.400")]
    assert stack_check.compare(pcbdoc.stack_layers(board), 4)["ok"] is True
    assert pcbdoc.stack_diffs(pcbdoc.read_stack(board), pcbdoc.stack_profile()) == []
    assert pcbdoc.copper_layer_count(board) == 4 and not board.with_name(board.name + ".stack-tmp").exists()
    container_ok(board)


@pytest.mark.parametrize("extra", [0, 1500])
def test_both_stream_growth_paths(board, extra):
    """0: the longer record fits the slack of its last sector; long material names: sectors are appended at the end of the file."""
    profile = pcbdoc.stack_profile()
    profile["dielectrics"] = [dict(d, material=d["material"] + "x" * (extra // 3)) for d in profile["dielectrics"]]
    size = board.stat().st_size
    pcbdoc.set_stack(board, profile)
    assert (board.stat().st_size > size) == bool(extra)
    assert pcbdoc.stack_diffs(pcbdoc.read_stack(board), profile) == []
    container_ok(board)
    pcbdoc.set_stack(board, pcbdoc.stack_profile())             # and back: the record shrinks, surplus sectors are freed
    assert pcbdoc.stack_diffs(pcbdoc.read_stack(board), pcbdoc.stack_profile()) == []
    container_ok(board)


def rewrite(path, key, value):
    """The test's own canary writer: one key of Board6 changed through grow_stream."""
    from altium import ole
    with olefile.OleFileIO(str(path)) as o:
        d = o.openstream(["Board6", "Data"]).read()
    text = d[4:-1].decode("latin-1")
    new, n = re.subn(r"(?<=[|\r])" + re.escape(key) + r"=[^|\r]*", f"{key}={value}", text, count=1)
    if not n:
        new = text + f"|{key}={value}"
    body = new.encode("latin-1") + b"\0"
    ole.grow_stream(path, "Board6/Data", struct.pack("<I", len(body)) + body)


def test_two_layer_board_is_refused_and_untouched(tmp_path):
    p = tmp_path / "Two.PcbDoc"
    shutil.copy(TWO, p)
    h = sha(p)
    with pytest.raises(pcbdoc.StackError):
        pcbdoc.set_stack(p, pcbdoc.stack_profile())
    assert sha(p) == h and list(tmp_path.iterdir()) == [p]


@pytest.mark.parametrize("key", ["V10_STACK_LAYER0_DIELHEIGHT", "V9_CACHE_LAYER0_LAYERID"])
def test_an_unknown_format_is_refused_and_the_file_is_byte_identical(board, key):
    rewrite(board, key, "1mil")
    h = sha(board)
    if key.startswith("V9_CACHE"):                                  # the cache copy no longer names a stack layer
        rec = board6(board)
        k = next(k for k, v in rec.items() if re.fullmatch(r"V9_CACHE_LAYER\d+_LAYERID", k) and v == rec["V9_STACK_LAYER4_LAYERID"])
        rewrite(board, k, "123")
        h = sha(board)
    with pytest.raises(pcbdoc.StackError):
        pcbdoc.set_stack(board, pcbdoc.stack_profile())
    assert sha(board) == h and list(board.parent.iterdir()) == [board]


def test_a_failed_read_back_leaves_the_file(board, monkeypatch):
    h = sha(board)
    monkeypatch.setattr(pcbdoc, "stack_diffs", lambda got, profile: ["wrong"])
    with pytest.raises(pcbdoc.StackError):
        pcbdoc.set_stack(board, pcbdoc.stack_profile())
    assert sha(board) == h and list(board.parent.iterdir()) == [board]


GOOD_ALTIUM = ["stackdiel Top Layer|copper_mil=1.6|type=2|height_mil=8.284|er=4.4",
               "stackdiel Mid-Layer 1|copper_mil=0.6|type=1|height_mil=41.929|er=4.6",
               "stackdiel Mid-Layer 2|copper_mil=0.6|type=2|height_mil=8.284|er=4.4", "stackdiel Bottom Layer|copper_mil=1.6"]


# ---- ensure_stack (no Altium: run_commands only records) -----------------------------------------------------------------------------
@pytest.fixture
def altium(monkeypatch):
    sent, state = [], {"doc": "docstate closed", "diel": list(GOOD_ALTIUM)}

    def run(commands, **kw):
        sent.extend(c[0] for c in commands)
        if any(c[0] == "STACKDIEL" for c in commands):
            return state["diel"]
        return [state["doc"]] if any(c[0] == "DOCSTATE" for c in commands) else []
    monkeypatch.setattr(bridge, "run_commands", run)
    return sent, state


def test_a_default_four_layer_board_gets_the_values_without_adding_layers(board, altium):
    assert bridge.ensure_stack("p.PrjPcb", board, 4) is False
    assert stack_check.compare(pcbdoc.stack_layers(board), 4)["ok"] is True
    assert altium[0] == ["PROJECT", "DOCSTATE", "PROJECT", "REVERT", "PROJECT", "STACKDIEL"]     # the last two: Altium's own read of what was written
    altium[0].clear()
    h = sha(board)
    assert bridge.ensure_stack("p.PrjPcb", board, 4) is False and altium[0] == [] and sha(board) == h      # already right: nothing sent


def test_one_random_dielectric_corrupted_fails_and_is_left_alone(board, altium):
    pcbdoc.set_stack(board, pcbdoc.stack_profile())
    good = board.read_bytes()
    rnd = random.SystemRandom()
    for _ in range(6):
        board.write_bytes(good)
        n, field = rnd.choice((4, 6, 8)), rnd.choice(("DIELHEIGHT", "DIELCONST"))
        value = f"{rnd.uniform(20, 30):.4f}mil" if field == "DIELHEIGHT" else f"{rnd.uniform(5, 6):.3f}"
        rewrite(board, f"V9_STACK_LAYER{n}_{field}", value)
        h = sha(board)
        with pytest.raises(bridge.StackNotVerified) as e:
            bridge.ensure_stack("p.PrjPcb", board, 4)
        assert "JLC04161H-7628" in str(e.value) and sha(board) == h, (n, field, str(e.value))


def test_a_difference_in_an_older_family_alone_also_fails(board, altium):
    pcbdoc.set_stack(board, pcbdoc.stack_profile())
    rewrite(board, "LAYER1DIELCONST", "4.800")
    with pytest.raises(bridge.StackNotVerified):
        bridge.ensure_stack("p.PrjPcb", board, 4)


def test_altium_reading_something_else_after_the_write_fails(board, altium):
    altium[1]["diel"][1] = "stackdiel Mid-Layer 1|copper_mil=0.6|type=0|height_mil=12.6|er=4.8"
    with pytest.raises(bridge.StackNotVerified) as e:
        bridge.ensure_stack("p.PrjPcb", board, 4)
    assert "Altium does not read" in str(e.value) and "L2-L3" in str(e.value)
    assert stack_check.compare(pcbdoc.stack_layers(board), 4)["ok"] is True        # the file itself was written right


def test_altium_not_answering_after_the_write_is_not_verified(board, altium, monkeypatch):
    real = bridge.run_commands

    def run(commands, **kw):
        if any(c[0] == "STACKDIEL" for c in commands):
            raise bridge.BridgeError("no answer")
        return real(commands, **kw)
    monkeypatch.setattr(bridge, "run_commands", run)
    with pytest.raises(bridge.StackNotVerified) as e:
        bridge.ensure_stack("p.PrjPcb", board, 4)
    assert "could not be asked to confirm" in str(e.value)


def test_unsaved_changes_stop_before_anything_is_closed_or_written(board, altium):
    altium[1]["doc"] = "docstate open modified=1"
    h = sha(board)
    with pytest.raises(bridge.StackBoardDirty) as e:
        bridge.ensure_stack("p.PrjPcb", board, 4)
    assert "REVERT" not in altium[0] and sha(board) == h
    assert str(e.value).startswith("The board is open in Altium with unsaved changes")


def test_a_two_layer_project_never_gets_a_four_layer_stack(tmp_path, altium):
    p = tmp_path / "Two.PcbDoc"
    shutil.copy(TWO, p)
    h = sha(p)
    assert bridge.ensure_stack("p.PrjPcb", p, 2) is False and altium[0] == [] and sha(p) == h


def test_the_manifest_facts_name_the_code(board):
    pcbdoc.set_stack(board, pcbdoc.stack_profile())
    c = stack_check.compare(pcbdoc.stack_layers(board), 4)
    assert c["code"] == "JLC04161H-7628" and c["ok"] is True


def test_the_altium_side_check_compares_what_altium_reports(monkeypatch):
    lines = ["stackdiel Top Layer|copper_mil=1.6|type=2|height_mil=8.284|er=4.4",
             "stackdiel Mid-Layer 1|copper_mil=0,6|type=1|height_mil=41.929|er=4,6",
             "stackdiel Mid-Layer 2|copper_mil=0.6|type=2|height_mil=8.284|er=4.4", "stackdiel Bottom Layer|copper_mil=1.6"]
    monkeypatch.setattr(bridge, "run_commands", lambda c, **kw: lines)
    assert bridge.stack_altium_check("p", "b") == []
    lines[1] = "stackdiel Mid-Layer 1|copper_mil=0.6|type=0|height_mil=12.6|er=4.8"
    assert "L2-L3" in bridge.stack_altium_check("p", "b")[0]
    lines[1] = "stackdiel Mid-Layer 1|copper_mil=1.4"           # another copper weight, no dielectric reported
    found = bridge.stack_altium_check("p", "b")
    assert "copper L2" in found[0] and "not read" in found[1]
    del lines[2]
    assert "3 copper layers" in bridge.stack_altium_check("p", "b")[0]


def test_the_stack_is_read_through_typed_layer_objects():
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="ascii")
    body = pas[pas.index("procedure PcbStackDiel("):pas.index("procedure PcbStack(")]
    assert "L    : IPCB_LayerObject;" in body and "B.ElectricalLayerIterator" in body and "L.CopperThickness" in body
