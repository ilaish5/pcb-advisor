"""Tests for SchDoc binary-record OWNERINDEX alignment and %UTF8% shadow-key decoding.

Synthetic OLE v3 SchDoc fixture builder adapted from altium-mcp (MIT),
server/tests/test_schematic_check.py (commit c0f86da).
"""
import pathlib
import struct
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from altium.ole import kv, text_records  # noqa: E402
from altium.schdoc import is_blank_sheet, read_schdoc  # noqa: E402

FREE, END = 0xFFFFFFFF, 0xFFFFFFFE
FIXTURES = REPO / "tests" / "fixtures" / "altium" / "project"


def _build_ole_schdoc(file_header_blob: bytes) -> bytes:
    """Build a valid version-3 OLE compound file holding a FileHeader stream (readable by olefile)."""
    sector = 512
    pad = lambda b, n: b + b"\0" * (-len(b) % n)  # noqa: E731
    use_mini = len(file_header_blob) < 4096

    def entry(name: str, obj_type: int, start: int, size: int, child: int = FREE) -> bytes:
        raw = name.encode("utf-16-le") + b"\0\0" if name else b""
        e = raw.ljust(64, b"\0") + struct.pack("<HBB", len(raw), obj_type, 1)
        e += struct.pack("<III", FREE, FREE, child) + b"\0" * 36
        return e + struct.pack("<IQ", start, size)

    fat = [FREE] * (sector // 4)
    fat[0] = 0xFFFFFFFD  # FAT sector
    fat[1] = END         # directory sector

    if use_mini:
        mini = pad(file_header_blob or b"\0", 64)
        mini_padded = pad(mini, sector)
        mini_sectors = len(mini_padded) // sector
        minifat_sector = 2
        first_ministream = 3
        fat[minifat_sector] = END
        for k in range(mini_sectors):
            fat[first_ministream + k] = first_ministream + k + 1 if k < mini_sectors - 1 else END
        minifat = [FREE] * (sector // 4)
        n_mini = len(mini) // 64
        for k in range(n_mini):
            minifat[k] = k + 1 if k < n_mini - 1 else END
        directory = (
            entry("Root Entry", 5, first_ministream, len(mini), child=1)
            + entry("FileHeader", 2, 0, len(file_header_blob))
            + entry("", 0, FREE, 0)
            + entry("", 0, FREE, 0)
        )
        header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16
        header += struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
        header += struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, minifat_sector, 1, END, 0)
        header += struct.pack("<109I", 0, *([FREE] * 108))
        return header + struct.pack(f"<{sector // 4}I", *fat) + directory + struct.pack(f"<{sector // 4}I", *minifat) + mini_padded

    big_padded = pad(file_header_blob, sector)
    big_sectors = len(big_padded) // sector
    first_big = 2
    for k in range(big_sectors):
        fat[first_big + k] = first_big + k + 1 if k < big_sectors - 1 else END
    directory = (
        entry("Root Entry", 5, END, 0, child=1)
        + entry("FileHeader", 2, first_big, len(file_header_blob))
        + entry("", 0, FREE, 0)
        + entry("", 0, FREE, 0)
    )
    header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16
    header += struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
    header += struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, END, 0, END, 0)
    header += struct.pack("<109I", 0, *([FREE] * 108))
    return header + struct.pack(f"<{sector // 4}I", *fat) + directory + big_padded


def _text_rec(fields: dict[str, str | bytes]) -> bytes:
    """Encode one pipe-delimited text record with 4-byte little-endian length header (flag=0)."""
    parts = [b""]
    for k, v in fields.items():
        kb = k.encode("latin-1")
        vb = v if isinstance(v, bytes) else str(v).encode("cp1252")
        parts.append(kb + b"=" + vb)
    body = b"|".join(parts) + b"|\0"
    return struct.pack("<I", len(body)) + body


def _binary_rec(payload: bytes, flag: int = 1) -> bytes:
    """Encode one binary record (non-zero high byte in 4-byte length header)."""
    return struct.pack("<I", ((flag & 0xFF) << 24) | len(payload)) + payload


def test_text_records_keeps_binary_slots_when_requested():
    blob = _text_rec({"RECORD": "31"}) + _binary_rec(b"\x01\x02\x03\x04", flag=1) + _text_rec({"RECORD": "1"})
    kept = text_records(blob, keep_binary=True)
    assert len(kept) == 3
    assert kept[0]["RECORD"] == "31"
    assert kept[1] is None
    assert kept[2]["RECORD"] == "1"

    skipped = text_records(blob, keep_binary=False)
    assert [r["RECORD"] for r in skipped] == ["31", "1"]


def test_text_records_defaults_to_latin1_and_supports_cp1252():
    """text_records keeps latin-1 as the default encoding; cp1252 is opt-in (used by SchDoc)."""
    blob = _text_rec({"TEXT": b"bytes \x80 \x96"})
    default_rec = text_records(blob)[0]
    assert default_rec["TEXT"] == "bytes \x80 \x96"
    cp1252_rec = text_records(blob, encoding="cp1252")[0]
    assert cp1252_rec["TEXT"] == "bytes \u20ac \u2013"


def test_schdoc_binary_records_keep_ownerindex_aligned(tmp_path):
    """A binary record before a component must not shift OWNERINDEX of its designator, pins, parameters or footprint."""
    # Body indices (after sheet header at recs[0]):
    #   body[0]: RECORD=31 (sheet)
    #   body[1]: binary record (flag=1) -> None
    #   body[2]: binary record (flag=2) -> None
    #   body[3]: RECORD=1  (component R1) -> children must use OWNERINDEX=3
    #   body[4]: RECORD=34 (designator R1, OWNERINDEX=3)
    #   body[5]: RECORD=2  (pin 1, OWNERINDEX=3)
    #   body[6]: RECORD=2  (pin 2, OWNERINDEX=3)
    #   body[7]: RECORD=41 (Comment parameter, OWNERINDEX=3)
    #   body[8]: RECORD=44 (impl list, OWNERINDEX=3)
    #   body[9]: RECORD=45 (footprint R0603, OWNERINDEX=8)
    blob = b"".join([
        _text_rec({"HEADER": "Protel for Windows - Schematic Capture Binary File Version 5.0"}),
        _text_rec({"RECORD": "31", "FONTIDCOUNT": "1", "SIZE1": "10", "FONTNAME1": "Times New Roman"}),
        _binary_rec(b"\xde\xad\xbe\xef\x00\x01", flag=1),
        _binary_rec(b"\x10\x20\x30", flag=2),
        _text_rec({"RECORD": "1", "LIBREFERENCE": "RES", "LOCATION.X": "100", "LOCATION.Y": "100", "UNIQUEID": "UIDR1"}),
        _text_rec({"RECORD": "34", "OWNERINDEX": "3", "TEXT": "R1", "LOCATION.X": "105", "LOCATION.Y": "110"}),
        _text_rec({"RECORD": "2", "OWNERINDEX": "3", "DESIGNATOR": "1", "NAME": "P1", "LOCATION.X": "100", "LOCATION.Y": "100", "PINLENGTH": "20", "PINCONGLOMERATE": "0"}),
        _text_rec({"RECORD": "2", "OWNERINDEX": "3", "DESIGNATOR": "2", "NAME": "P2", "LOCATION.X": "100", "LOCATION.Y": "90", "PINLENGTH": "20", "PINCONGLOMERATE": "2"}),
        _text_rec({"RECORD": "41", "OWNERINDEX": "3", "NAME": "Comment", "TEXT": "10k?", "%UTF8%TEXT": "10k\u03a9".encode("utf-8")}),
        _text_rec({"RECORD": "44", "OWNERINDEX": "3"}),
        _text_rec({"RECORD": "45", "OWNERINDEX": "8", "MODELTYPE": "PCBLIB", "MODELNAME": "R0603", "ISCURRENT": "T"}),
    ])
    sch = tmp_path / "binary_ownerindex.SchDoc"
    sch.write_bytes(_build_ole_schdoc(blob))

    doc = read_schdoc(sch)
    assert len(doc["components"]) == 1
    comp = doc["components"][0]
    assert comp["ref"] == "R1"
    assert comp["comment"] == "10k\u03a9"
    assert comp["footprint"] == "R0603"
    assert [p["number"] for p in comp["pins"]] == ["1", "2"]
    assert doc["fonts"][1]["name"] == "Times New Roman"


def test_schdoc_utf8_shadow_keys_and_hebrew(tmp_path):
    """%UTF8% shadow keys decode Unicode and Hebrew (incl. alef 0xD7 0x90 undefined in cp1252) and drop shadow keys."""
    hebrew = "\u05d0\u05d1\u05d2 \u05e9\u05dc\u05d5\u05dd"  # אבג שלום (א = \xd7\x90)
    blob = b"".join([
        _text_rec({"HEADER": "Protel for Windows - Schematic Capture Binary File Version 5.0"}),
        _text_rec({"RECORD": "31", "FONTIDCOUNT": "1", "SIZE1": "10", "FONTNAME1": "Arial"}),
        _text_rec({
            "RECORD": "1",
            "LIBREFERENCE": "CAP",
            "%UTF8%COMPONENTDESCRIPTION": f"Cap {hebrew} \u00b15%".encode("utf-8"),
            "COMPONENTDESCRIPTION": "Cap ???",
        }),
        _text_rec({"RECORD": "34", "OWNERINDEX": "1", "TEXT": "C1"}),
        _text_rec({
            "RECORD": "41",
            "OWNERINDEX": "1",
            "NAME": "Comment",
            "TEXT": "0.10uF",
            "%UTF8%TEXT": "0.10\u00b5F".encode("utf-8"),
        }),
        _text_rec({
            "RECORD": "41",
            "OWNERINDEX": "1",
            "NAME": "Note",
            "TEXT": b"fallback-cp1252 \x80 \x96",  # € and – in cp1252
            "%UTF8%TEXT": b"\xff\xfeinvalid-utf8",  # invalid UTF-8 must fail closed and keep cp1252 value
        }),
        _text_rec({
            "RECORD": "25",
            "LOCATION.X": "50",
            "LOCATION.Y": "50",
            "TEXT": "???",
            "%UTF8%TEXT": hebrew.encode("utf-8"),
        }),
        _text_rec({
            "RECORD": "28",
            "TEXT": "???",
            "%UTF8%TEXT": f"Title: {hebrew}".encode("utf-8"),
        }),
    ])
    sch = tmp_path / "utf8_hebrew.SchDoc"
    sch.write_bytes(_build_ole_schdoc(blob))

    doc = read_schdoc(sch)
    comp = doc["components"][0]
    assert comp["ref"] == "C1"
    assert comp["description"] == f"Cap {hebrew} \u00b15%"
    assert comp["comment"] == "0.10\u00b5F"
    assert comp["params"]["Note"] == "fallback-cp1252 \u20ac \u2013"
    assert doc["net_labels"][0]["text"] == hebrew
    assert doc["text_frames"] == [f"Title: {hebrew}"]

    # Verify %UTF8% shadow keys are removed from raw records
    recs = text_records(blob, keep_binary=True)
    for r in recs:
        if r is not None:
            assert not any(k.startswith("%UTF8%") for k in r)


def test_kv_decodes_utf8_shadow_keys():
    # Simulate cp1252-decoded string carrying UTF-8 bytes for "±5%" (\xc2\xb15%)
    raw = "|TEXT=?5%|%UTF8%TEXT=\xc2\xb15%|"
    parsed = kv(raw)
    assert parsed["TEXT"] == "\u00b15%"
    assert "%UTF8%TEXT" not in parsed


def test_is_blank_sheet_fails_closed_on_binary_record(tmp_path):
    """A sheet containing a binary record is not treated as blank."""
    blank_blob = b"".join([
        _text_rec({"HEADER": "Protel for Windows - Schematic Capture Binary File Version 5.0"}),
        _text_rec({"RECORD": "31"}),
        _text_rec({"RECORD": "28", "TEXT": "Title block"}),
    ])
    blank_sch = tmp_path / "blank.SchDoc"
    blank_sch.write_bytes(_build_ole_schdoc(blank_blob))
    assert is_blank_sheet(blank_sch) is True

    with_bin = tmp_path / "with_bin.SchDoc"
    with_bin.write_bytes(_build_ole_schdoc(blank_blob + _binary_rec(b"\x00\x01\x02")))
    assert is_blank_sheet(with_bin) is False


def test_real_schdoc_fixtures_decode_utf8_shadow_keys():
    """Real project fixtures decode %UTF8% fields (€/±/µ/°) cleanly without leaking shadow keys."""
    can = read_schdoc(FIXTURES / "CAN_Interface.SchDoc")
    all_params = [v for c in can["components"] for v in c["params"].values()]
    assert any("\u00b1" in v for v in all_params)
    assert all("\u00c2\u00b1" not in v for v in all_params)

    dig = read_schdoc(FIXTURES / "Digital_IO.SchDoc")
    dig_params = [v for c in dig["components"] for v in c["params"].values()]
    assert any("\u00b5F" in v for v in dig_params)
