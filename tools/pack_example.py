"""Dev helper, not part of the advisor: pack a finished project and its Altium folder as a shipped example (examples/<name>/).

    python tools/pack_example.py <advisor project folder> <Altium project folder> [<folder the board was in before> ...]

An earlier folder (the board was made there, then copied) is given last: the old lines of the logs name it, and they get the same marks.

What it does, so that a fresh install opens the example with every stage as it was left:
  - the Altium files go to examples/<name>/altium/ (no backups, no history, no loose 3D models: the PcbLib holds them);
  - machine paths in the text files become @@..@@ marks, which workspace.py turns into the real folder when it copies the example;
  - the Windows user name in a PcbDoc and the author name in a PDF are replaced, same length, and the file's recorded SHA-256 with it;
  - files.json keeps each file's time: "is this output newer than the board" must hold after a git checkout too;
  - vendor datasheets, chats, usage and activity logs are left out.
"""
import hashlib
import json
import pathlib
import re
import shutil
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
TEXT = {".json", ".jsonl", ".md", ".txt", ".html", ".csv", ".kicad_mod"}
SKIP_PROJECT = re.compile(r"^(activity|usage-log|turns-log)\.jsonl$|^chats/.|^artifacts/|^part-cards/|^bom\.json$|^ops\.json$|^mcp-netlist-snapshots/|^altium-seen\.json$"
                          r"|^sources/.*\.(pdf|txt)$|\.(step|wrl)$|^exports/.*_order_manifest\.json$|^idea-(versions|diagram-history)\.json$|\.lock$")
SKIP_ALTIUM = re.compile(r"^\.advisor-backup/|^History/|^__Previews/|^Project Logs|^Library/3D/|\.PrjPcbStructure$")


def _anonymous(data):
    """User names out of a PcbDoc (view settings path) and a PDF (Author), without moving a byte."""
    data = re.sub(rb"(C:\\Users\\)([^\\|]+)(\\AppData)", lambda m: m[1] + b"Public".ljust(len(m[2]), b"_")[:len(m[2])] + m[3], data)
    data = re.sub(rb"(C\x00:\x00\\\x00U\x00s\x00e\x00r\x00s\x00\\\x00)((?:[^\\\x00]\x00)+)(\\\x00A\x00p\x00p\x00D\x00a\x00t\x00a\x00)",
                  lambda m: m[1] + "Public".ljust(len(m[2]) // 2, "_")[:len(m[2]) // 2].encode("utf-16-le") + m[3], data)
    return re.sub(rb"(/Author \()([^)]*)(\))", lambda m: m[1] + b"pcb-advisor".ljust(len(m[2]))[:len(m[2])] + m[3], data)


def _marks(folder, mark):
    p = str(folder).rstrip("\\/")
    return [(p.replace("\\", "\\\\"), f"@@{mark}_JSON@@"), (p, f"@@{mark}@@"), (p.replace("\\", "/"), f"@@{mark}_FWD@@")]


def main(src, alt, *before):
    src, alt = pathlib.Path(src).resolve(), pathlib.Path(alt).resolve()
    old = [m for b in before for m in _marks(pathlib.Path(b), "PROJECT" if pathlib.Path(b).name == src.name else "ALTIUM")]
    dest = REPO / "examples" / src.name
    if dest.exists():
        shutil.rmtree(dest)
    times, shas = {}, {}
    for root, sub, skip in ((alt, "altium", SKIP_ALTIUM), (src, "", SKIP_PROJECT)):       # the Altium files first: their new hashes go into the project's records
        for f in sorted(root.rglob("*")):
            rel = f.relative_to(root).as_posix()
            if not f.is_file() or skip.search(rel):
                continue
            out = dest / sub / rel
            data = f.read_bytes()
            if f.suffix.lower() in (".pcbdoc", ".pdf"):
                new = _anonymous(data)
                if new != data:
                    shas[hashlib.sha256(data).hexdigest()] = hashlib.sha256(new).hexdigest()
                    data = new
            elif not sub and f.suffix.lower() in TEXT:
                t = data.decode("utf-8")
                for a, b in [*_marks(alt, "ALTIUM"), *_marks(src, "PROJECT"), *old]:
                    t = re.sub(re.escape(a), lambda _m, b=b: b, t, flags=re.I)
                for a, b in shas.items():
                    t = t.replace(a, b)
                data = t.encode("utf-8")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            times[(f"{sub}/" if sub else "") + rel] = int(f.stat().st_mtime)
    (dest / "chats").mkdir(exist_ok=True)
    (dest / "chats" / ".gitkeep").write_bytes(b"")
    (dest / "files.json").write_text(json.dumps(times, indent=0, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {dest}: {len(times)} files")


if __name__ == "__main__":
    main(*sys.argv[1:])
