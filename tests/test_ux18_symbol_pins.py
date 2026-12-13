"""UX 18 (alti-S3: U3 symbol with numbers for names, U6 pin "~{CS}"): honest types, Altium overbar. (The line warning for a nameless symbol is main's L02 in partlib._fix_pins.)"""
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import partlib  # noqa: E402
import partlib_convert as conv  # noqa: E402
import pinnames  # noqa: E402
import pintable  # noqa: E402


def kicad(names):
    pins = "".join(f'(pin input line (at -5.08 {-2.54 * i} 0) (length 2.54) (name "{n}") (number "{i + 1}"))'
                   for i, n in enumerate(names))
    return f'(kicad_symbol_lib (symbol "X" {pins}))'


def types(names):
    return {p["type"] for p in conv.convert_symbols(kicad(names))[0]["pins"]}


def test_a_symbol_with_numbers_for_names_gets_passive_pins_and_keeps_its_numbers():
    (sym,) = conv.convert_symbols(kicad(["1", "2", "3"]))
    assert [p["name"] for p in sym["pins"]] == ["1", "2", "3"] and types(["1", "2", "3"]) == {"Passive"}
    assert [p["type"] for p in conv.convert_symbols(kicad(["IN", "2"]))[0]["pins"]] == ["Input", "Passive"] and not conv.unnamed_pins(sym["pins"][:0])


def test_overbar_markup_becomes_altium_notation():
    assert conv.altium_name("~{CS}") == "C\\S\\"
    assert conv.altium_name("PA0/~{RESET}/UPDI") == "PA0/R\\E\\S\\E\\T\\/UPDI"
    assert conv.altium_name("SDA") == "SDA"


@pytest.mark.parametrize("written", ["C\\S\\", "~{CS}"])
def test_an_overlined_name_still_matches_the_netlist_and_the_datasheet(written):
    for sheet in ("CS", "/CS", "~CS", "~{CS}"):
        assert pinnames.forms(sheet) & pinnames.forms(written), sheet
    assert pinnames.bare(written) == "CS" and pinnames.shown(written) == "~CS"


@pytest.mark.parametrize("name, cell", [("C\\S\\", "/CS"), ("H\\O\\L\\D\\/R\\E\\S\\E\\T\\/IO3", "/HOLD or /RESET (IO3)")])
def test_the_datasheet_check_reads_the_altium_notation(monkeypatch, name, cell):
    seen = []
    monkeypatch.setattr(pintable, "find_tables", lambda text: [])
    assert pintable.name_matches(pinnames.shown(name), cell)
    monkeypatch.setattr(pintable, "_units", lambda *a, **k: seen.append(1) or [])
    assert pintable.check(["x"], [("1", name)])["verify"] == "unchecked"


def test_the_built_symbol_writes_the_overbar_in_altium_notation(monkeypatch, tmp_path):
    lines = [{"key": "U3", "refs": ["U3"], "mpn": "ESD6", "lcsc": "C7519"},
             {"key": "J1", "refs": ["J1"], "mpn": "HDR3", "lcsc": "C200"},
             {"key": "U6", "refs": ["U6"], "mpn": "FLASH", "lcsc": "C300"}]
    names = {"C7519": ["1", "2", "3"], "C200": ["1", "2", "3"], "C300": ["~{CS}", "DO", "GND"]}
    monkeypatch.setattr(partlib, "library_dir", lambda p: tmp_path)
    monkeypatch.setattr(partlib, "_sheet_pins", lambda p: {})
    monkeypatch.setattr(partlib.store, "supply_for", lambda p: {})
    monkeypatch.setattr(partlib.store, "bom_lines", lambda p: lines)
    monkeypatch.setattr(partlib.partlib_mech, "mech_specs", lambda p: [])
    monkeypatch.setattr(partlib.partlib_mech, "mech_signature", lambda p: "")
    monkeypatch.setattr(partlib.partlib_mech, "annotate", lambda *a: None)
    monkeypatch.setattr(partlib, "_finish_footprints", lambda *a: None)

    def fetch(cid, dest):
        (dest / "lib.pretty").mkdir(parents=True)
        (dest / "lib.kicad_sym").write_text(kicad(names[cid]), encoding="utf-8")
        (dest / "lib.pretty" / "F.kicad_mod").write_text(
            '(footprint "F" (layer "F.Cu") (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))', encoding="utf-8")
        return True, ""
    man = partlib.prepare("p", fetcher=fetch)
    assert man["J1"]["symbol"] and man["U6"]["symbol"]
    spec = (tmp_path / "build" / "symbols_spec.txt").read_text(encoding="cp1252")
    assert "|C\\S\\|" in spec and "~{" not in spec
