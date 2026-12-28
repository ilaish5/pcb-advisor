"""Tests for locked .PcbLib temp-copy read and 31-char storage lookup in scripts/altium/lib.py."""
import contextlib
import io
import os
import pathlib
import struct
import tempfile

import pytest

from altium import lib as altlib
from altium.ole import AltiumReadError

FIXTURE_PCBLIB = pathlib.Path(__file__).parent / "fixtures" / "altium" / "built" / "Fixture-Lib.PcbLib"


class FakeOle:
    """Minimal OleFileIO stub recording which streams were opened."""

    def __init__(self, storages: dict[str, tuple[str, bytes]]):
        # storages: {storage_name: (pattern, data_bytes)}
        self._streams: dict[tuple[str, ...], bytes] = {}
        self._entries: list[list[str]] = []
        self.opened: list[str] = []
        for sname, (pattern, data) in storages.items():
            raw_par = f"|PATTERN={pattern}|DESCRIPTION=desc-{pattern}|".encode("cp1252") + b"\x00"
            par_blob = struct.pack("<I", len(raw_par)) + raw_par
            self._streams[(sname, "Parameters")] = par_blob
            self._streams[(sname, "Data")] = data
            self._entries.append([sname, "Parameters"])
            self._entries.append([sname, "Data"])

    def listdir(self, streams=True, storages=False):
        return list(self._entries)

    def exists(self, parts):
        key = tuple(parts.split("/")) if isinstance(parts, str) else tuple(parts)
        return key in self._streams

    def openstream(self, parts):
        key = tuple(parts.split("/")) if isinstance(parts, str) else tuple(parts)
        self.opened.append("/".join(key))
        return io.BytesIO(self._streams[key])

    def close(self):
        pass


def test_locked_pcblib_reads_via_temp_copy_and_deletes_temp(monkeypatch):
    real_open = altlib.open_doc
    real_mkstemp = tempfile.mkstemp
    created_temps: list[str] = []

    def tracking_mkstemp(*args, **kwargs):
        fd, path = real_mkstemp(*args, **kwargs)
        created_temps.append(path)
        return fd, path

    def locked_open(path):
        if pathlib.Path(path) == FIXTURE_PCBLIB:
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real_open(path)

    monkeypatch.setattr(altlib.tempfile, "mkstemp", tracking_mkstemp)
    monkeypatch.setattr(altlib, "open_doc", locked_open)

    res = altlib.read_pcblib(FIXTURE_PCBLIB)
    assert res["file"] == str(FIXTURE_PCBLIB)
    assert {f["name"] for f in res["footprints"]} == {"R0603", "SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL"}
    assert len(created_temps) == 1
    assert not os.path.exists(created_temps[0])


def test_locked_pcblib_temp_copy_deleted_on_copy_error_and_fails_closed(monkeypatch):
    real_mkstemp = tempfile.mkstemp
    created_temps: list[str] = []

    def tracking_mkstemp(*args, **kwargs):
        fd, path = real_mkstemp(*args, **kwargs)
        created_temps.append(path)
        return fd, path

    def locked_open(path):
        raise PermissionError("locked")

    def locked_copy(src, dst):
        raise PermissionError("exclusive lock")

    monkeypatch.setattr(altlib.tempfile, "mkstemp", tracking_mkstemp)
    monkeypatch.setattr(altlib, "open_doc", locked_open)
    monkeypatch.setattr(altlib.shutil, "copyfile", locked_copy)

    with pytest.raises(AltiumReadError, match="not read"):
        altlib.read_pcblib(FIXTURE_PCBLIB)

    assert len(created_temps) == 1
    assert not os.path.exists(created_temps[0])


def test_locked_pcblib_temp_copy_deleted_when_body_raises(monkeypatch):
    real_open = altlib.open_doc
    real_mkstemp = tempfile.mkstemp
    created_temps: list[str] = []

    def tracking_mkstemp(*args, **kwargs):
        fd, path = real_mkstemp(*args, **kwargs)
        created_temps.append(path)
        return fd, path

    def locked_open(path):
        if pathlib.Path(path) == FIXTURE_PCBLIB:
            raise AltiumReadError(str(path), "cannot open OLE document: sharing violation")
        return real_open(path)

    monkeypatch.setattr(altlib.tempfile, "mkstemp", tracking_mkstemp)
    monkeypatch.setattr(altlib, "open_doc", locked_open)

    with pytest.raises(RuntimeError, match="boom"):
        with altlib._open_pcblib(FIXTURE_PCBLIB) as ole:
            assert len(created_temps) == 1
            assert os.path.exists(created_temps[0])
            assert ole._altium_path == str(FIXTURE_PCBLIB)
            raise RuntimeError("boom")

    assert not os.path.exists(created_temps[0])


def test_non_ole_and_missing_pcblib_fail_closed_without_temp_copy(tmp_path, monkeypatch):
    created_temps: list[str] = []
    monkeypatch.setattr(altlib.tempfile, "mkstemp", lambda *a, **kw: created_temps.append("x") or (0, "x"))

    with pytest.raises(AltiumReadError, match="not read"):
        altlib.read_pcblib(tmp_path / "missing.PcbLib")

    bad = tmp_path / "bad.PcbLib"
    bad.write_bytes(b"not an ole file")
    with pytest.raises(AltiumReadError, match="not an OLE compound document"):
        altlib.read_pcblib(bad)

    assert created_temps == []


def test_31_char_storage_lookup_prioritizes_prefix_and_handles_disambiguated_names(tmp_path, monkeypatch):
    long_name = "QFN50P500X300X160-17N-LONGER-THAN-31"
    assert len(long_name) > 31
    truncated = long_name[:31]
    assert len(truncated) == 31

    disambig_name = "QFN50P500X300X160-17N-LONGER-THAN-32"
    disambig_storage = "QFN50P500X300X160-17N-LONGER-T1"  # Altium collision suffix

    fake_ole = FakeOle({
        "UNRELATED_A": ("UNRELATED_A", b""),
        "UNRELATED_B": ("UNRELATED_B", b""),
        truncated: (long_name, b""),
        disambig_storage: (disambig_name, b""),
    })
    dummy = tmp_path / "fake.PcbLib"
    dummy.write_bytes(b"placeholder")

    @contextlib.contextmanager
    def fake_open_pcblib(path):
        yield fake_ole

    monkeypatch.setattr(altlib, "_open_pcblib", fake_open_pcblib)

    # 1. Exact 31-char prefix storage is checked FIRST, stopping before unrelated storages
    fp = altlib.find_footprint(dummy, long_name.lower())
    assert fp is not None
    assert fp["name"] == long_name
    assert fake_ole.opened == [f"{truncated}/Parameters", f"{truncated}/Data"]

    # 2. Disambiguated storage name (doesn't prefix-match full name) is still found via PATTERN fallback
    fake_ole.opened.clear()
    fp2 = altlib.find_footprint(dummy, disambig_name)
    assert fp2 is not None
    assert fp2["name"] == disambig_name
    assert f"{disambig_storage}/Parameters" in fake_ole.opened

    # 3. Missing footprint returns None
    assert altlib.find_footprint(dummy, "NO_SUCH_FOOTPRINT") is None


def test_find_footprint_on_real_fixture():
    fp = altlib.find_footprint(FIXTURE_PCBLIB, "soic-8_l5.0-w4.0-p1.27-ls6.0-bl")
    assert fp is not None
    assert fp["name"] == "SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL"
    assert len(fp["pads"]) == 8
    assert altlib.find_footprint(FIXTURE_PCBLIB, "MISSING") is None
