"""OLE container and record-level helpers for Altium Designer binary documents."""
import contextlib
import pathlib
import struct
import olefile


class AltiumReadError(Exception):
    """Raised when an Altium file or stream cannot be read or parsed."""

    def __init__(self, path: str, reason: str):
        super().__init__(f"{path}: {reason}")
        self.path = str(path)
        self.reason = reason


def kv(text: str) -> dict[str, str]:
    """Parse pipe-delimited |KEY=VAL| text records into an uppercase-key dict."""
    d = {}
    for part in text.split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            d[k.upper()] = v
    return d


def text_records(blob: bytes, prefix: int = 0) -> list[dict[str, str]]:
    """Parse length-prefixed text records; skip binary records (flag in high byte)."""
    out = []
    i = 0
    while i + prefix + 4 <= len(blob):
        i += prefix
        n = struct.unpack("<I", blob[i:i + 4])[0]
        flag = n >> 24
        n &= 0xFFFFFF
        body = blob[i + 4:i + 4 + n]
        i += 4 + n
        if flag:
            continue
        out.append(kv(body.rstrip(b"\0").decode("latin-1", "replace")))
    return out


def stream(ole: olefile.OleFileIO, name: str) -> bytes:
    """Read an OLE stream by name; raise AltiumReadError if missing."""
    path = getattr(ole, "_altium_path", getattr(getattr(ole, "fp", None), "name", "<ole>"))
    parts = name.split("/") if "/" in name else name
    if not ole.exists(parts):
        raise AltiumReadError(str(path), f"missing stream {name}")
    try:
        return ole.openstream(parts).read()
    except Exception as exc:
        raise AltiumReadError(str(path), f"cannot read stream {name}: {exc}") from exc


@contextlib.contextmanager
def open_doc(path):
    """Context manager yielding an OleFileIO; raises AltiumReadError on failure."""
    p = pathlib.Path(path)
    if not p.is_file():
        raise AltiumReadError(str(path), "file not found")
    if not olefile.isOleFile(str(path)):
        raise AltiumReadError(str(path), "not an OLE compound document")
    try:
        ole = olefile.OleFileIO(str(path))
    except Exception as exc:
        raise AltiumReadError(str(path), f"cannot open OLE document: {exc}") from exc
    ole._altium_path = str(path)
    try:
        yield ole
    finally:
        ole.close()


def grow_stream(path, name: str, new: bytes) -> None:
    """Replace a regular (not mini-) stream of a version 3 (512 byte sector) OLE file with `new`, longer or shorter, in place: the sector
    chain is rewritten, extended with sectors appended at the end of the file (the FAT sector that covers them must exist already) or the
    surplus sectors freed, and the directory entry's size is updated. Every other byte is left alone. Raises AltiumReadError instead of
    guessing. Call it only on a copy: a refusal part way leaves that copy half written."""
    p = pathlib.Path(path)

    def refuse(why):
        raise AltiumReadError(str(p), why)

    try:
        with olefile.OleFileIO(str(p)) as o:
            sid = o._find(name.split("/"))
            ent = o.direntries[sid]
            old_size, start = ent.size, ent.isectStart
            cutoff, nb_sect, first_dir, fat, sector = o.minisectorcutoff, o.nb_sect, o.first_dir_sector, list(o.fat), o.sector_size
    except Exception as exc:       # noqa: BLE001 - a corrupt DIFAT, FAT or directory: refused, nothing written
        refuse(f"the file cannot be read as an OLE document ({exc})")
    if sector != 512:
        refuse("only 512-byte-sector files are handled")
    if old_size < cutoff or len(new) < cutoff:
        refuse(f"{name} is (or would be) a mini stream, which is not handled")

    def chain_of(first):
        out, s = [], first
        while s < 0xFFFFFFFA:
            if s >= len(fat) or len(out) > len(fat):
                refuse("a broken sector chain")
            out.append(s)
            s = fat[s]
        return out

    chain, dchain = chain_of(start), chain_of(first_dir)
    if not (len(chain) * sector >= old_size > (len(chain) - 1) * sector):
        refuse("the sector chain does not match the stream size")
    with open(p, "r+b") as f:
        header = f.read(512)
        n_fat, dif_start, n_dif = (struct.unpack("<I", header[a:a + 4])[0] for a in (44, 68, 72))
        fsecs = list(struct.unpack("<109I", header[76:512]))
        s = dif_start
        for _ in range(n_dif):
            try:
                f.seek((s + 1) * sector)
                blk = struct.unpack("<128I", f.read(sector))
            except (struct.error, OSError, ValueError, OverflowError):
                refuse("a corrupt DIFAT chain")
            fsecs += blk[:127]
            s = blk[127]
        fsecs = [x for x in fsecs if x < 0xFFFFFFFA][:n_fat]

        def fat_set(s, val):
            k, off = divmod(s, sector // 4)
            if k >= len(fsecs):
                refuse("the file would need a new FAT sector")
            f.seek((fsecs[k] + 1) * sector + off * 4)
            f.write(struct.pack("<I", val))

        f.seek(0, 2)
        if f.tell() != (nb_sect + 1) * sector:
            refuse("unexpected file size (trailing bytes)")
        need = -(-len(new) // sector)
        if need > len(chain) and (nb_sect + need - len(chain) - 1) // (sector // 4) >= len(fsecs):
            refuse("the file would need a new FAT sector")
        while len(chain) < need:                                   # appended at the end of the file
            new_s, nb_sect = nb_sect, nb_sect + 1
            fat_set(chain[-1], new_s)
            fat_set(new_s, 0xFFFFFFFE)                              # end of chain
            chain.append(new_s)
            f.seek(0, 2)
            f.write(b"\0" * sector)
        if len(chain) > need:                                       # shrunk: the surplus sectors are freed
            fat_set(chain[need - 1], 0xFFFFFFFE)
            for s in chain[need:]:
                fat_set(s, 0xFFFFFFFF)
            chain = chain[:need]
        padded = new + b"\0" * (need * sector - len(new))
        for i, s in enumerate(chain):
            f.seek((s + 1) * sector)
            f.write(padded[i * sector:(i + 1) * sector])
        at = (dchain[sid // 4] + 1) * sector + (sid % 4) * 128 + 120     # the size field of the directory entry
        f.seek(at)
        if struct.unpack("<I", f.read(4))[0] != old_size:
            refuse("the directory entry is not where it was expected")
        f.seek(at)
        f.write(struct.pack("<I", len(new)))
