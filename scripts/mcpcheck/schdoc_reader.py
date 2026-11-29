"""Offline SchDoc record reader for the ported altium-mcp verifiers.

Ported from: coffeenmusic/altium-mcp, server/schdoc_reader.py
Source commit: c0f86da (2026-11-18)
License: MIT, Copyright (c) 2025 Siddharth Ahuja (see LICENSE-altium-mcp).

Reuses pcb-advisor's OLE reader (`scripts/altium/ole.py`: open_doc, stream, kv,
AltiumReadError) and pin-direction table (`scripts/altium/schdoc.py`:
PIN_DIRECTION) instead of duplicating a standalone MS-CFB parser.

Why a thin record layer stays here alongside `scripts/altium/schdoc.py`:
- `altium.ole.text_records` drops binary records, whereas OWNERINDEX counts
  them; `parse_records` preserves `None` placeholders so indices stay exact.
- `altium.schdoc._num` snaps coordinates within 0.02 unit (0.2 mil / 5 um),
  which would erase the micron-level slant and off-grid pin checks; `coord`
  returns exact mils from `<KEY>` + `<KEY>_FRAC`.
- Reads the optional "Additional" OLE stream for harness connectors (215-218).
"""
import pathlib
import struct
import sys

_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from altium.ole import AltiumReadError, kv, open_doc, stream  # noqa: E402
from altium.schdoc import PIN_DIRECTION  # noqa: E402

__all__ = [
    "AltiumReadError",
    "PIN_DIRECTION",
    "coord",
    "parse_records",
    "read_schdoc",
    "read_schdoc_streams",
]


def parse_records(blob: bytes) -> list:
    """Split a FileHeader or Additional stream into records. Binary records
    become None so list indices still match the OWNERINDEX numbering."""
    records, off = [], 0
    while off + 4 <= len(blob):
        header = struct.unpack_from("<I", blob, off)[0]
        length, kind = header & 0xFFFFFF, header >> 24
        if off + 4 + length > len(blob):
            raise ValueError(
                f"truncated record at offset {off}: declared {length} bytes, "
                f"only {len(blob) - off - 4} remaining"
            )
        body = blob[off + 4:off + 4 + length]
        off += 4 + length
        if kind != 0:
            records.append(None)
            continue
        text = body.rstrip(b"\x00").decode("cp1252", "replace")
        rec = kv(text)
        # UTF-8 copies of text fields are stored as %UTF8%KEY
        for k in [k for k in rec if k.startswith("%UTF8%")]:
            try:
                rec[k[6:]] = rec[k].encode("cp1252", "replace").decode("utf-8")
            except UnicodeDecodeError:
                pass
            del rec[k]
        records.append(rec)
    return records


def read_schdoc_streams(path) -> tuple:
    """The records of the "FileHeader" stream, and of the "Additional" stream
    that holds harness objects: connectors (215), their entries (216) and
    types (217), and signal harnesses (218). Additional is empty when the
    file has no such stream."""
    with open_doc(path) as ole:
        header_blob = stream(ole, "FileHeader")
        if not header_blob:
            raise AltiumReadError(str(path), "empty FileHeader stream")
        try:
            header_records = parse_records(header_blob)
        except ValueError as exc:
            raise AltiumReadError(str(path), f"corrupt FileHeader stream: {exc}") from exc
        if not any(isinstance(r, dict) and ("HEADER" in r or "RECORD" in r) for r in header_records):
            raise AltiumReadError(str(path), "empty or unreadable FileHeader stream")
        if ole.exists("Additional"):
            try:
                additional = parse_records(stream(ole, "Additional"))
            except ValueError as exc:
                raise AltiumReadError(str(path), f"corrupt Additional stream: {exc}") from exc
        else:
            additional = []
    return header_records, additional


def read_schdoc(path) -> list:
    """All records of a .SchDoc, the sheet header first (index -1 in OWNERINDEX
    terms is the header, so record i here is OWNERINDEX i - 1)."""
    return read_schdoc_streams(path)[0]


def coord(rec: dict, key: str) -> float:
    """A coordinate in mils. Stored as 10-mil units plus a _FRAC part in
    1/100000 of a unit, so metric sheets keep their exact positions."""
    whole = int(rec.get(key, 0) or 0)
    frac = int(rec.get(key + "_FRAC", 0) or 0)
    return (whole + frac / 100000.0) * 10.0
