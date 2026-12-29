"""Rebuild the two example boards of pcb-advisor on a Windows PC with Altium, and pack them back into examples/.

Run it from the repository's folder:            python tools/rebuild_examples.py
Continue after a stop (finished steps are skipped):   the same command again
See what it would do, without Altium:          python tools/rebuild_examples.py --dry-run

It works in its own workspace (the folder example-build next to the repository), so your projects are not touched.
It stops at the first step that fails, says why, and changes nothing in examples/ before both boards are done.
Every "checked by you" record is written only after you looked and typed y.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = pathlib.Path(__file__).resolve().parent.parent
DRY = "--dry-run" in sys.argv
PORT = 8977
HOME = REPO.parent / "example-build"
DONE = HOME / "rebuild-done.json"
REG, BLK = "Regulator-3V3", "Blinker-555"
CAP = {"mpn": "CA45-A010K226T", "lcsc": "C122643", "package": "CASE-A-3216-16(mm)", "value": "22uF",
       "description": "22uF 10V tantalum, case A", "role": "Output cap U1 VOUT (tantalum)"}
CAP_WHY = "The AMS1117 datasheet (section Stability) asks for a 22 uF solid tantalum capacitor on the output"


class Stop(Exception):
    pass


def call(project, path, body=None, timeout=3600):
    url = f"http://localhost:{PORT}{path}{'&' if '?' in path else '?'}project={project}"
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as f:
            out = json.loads(f.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            out = json.loads(raw)
        except ValueError:
            out = {"error": f"HTTP {exc.code}"}
        out.setdefault("error", f"HTTP {exc.code}")
    if isinstance(out, dict) and out.get("error"):
        raise Stop(f"{project} {path}: {out['error']}")
    return out


def yes(question):
    return input(f"{question} [y/n] ").strip().lower() in ("y", "yes")


def done():
    return json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else []


def step(name, fn):
    if name in done():
        print(f"  skip  {name} (done before)")
        return
    print(f"  ...   {name}", flush=True)
    t = time.time()
    said = fn()
    DONE.write_text(json.dumps([*done(), name]), encoding="utf-8")
    print(f"  ok    {name} ({time.time() - t:.0f} s){': ' + said if said else ''}", flush=True)


def altium_files(project):
    doc = json.loads((HOME / "projects" / project / "project.json").read_text(encoding="utf-8"))
    return pathlib.Path(doc["altium"]["project_file"])


# ------------------------------------------------------------------ the design changes of the regulator

def change_cap():
    rec = call(REG, "/api/bom/propose", {"line": "C2", "changes": CAP, "reason": CAP_WHY})
    call(REG, "/api/proposal", {"id": rec["proposed"]["id"], "decision": "approved"})
    line = next(x for x in call(REG, "/api/state")["bom"] if x["key"] == "C2")
    if line.get("mpn") != CAP["mpn"]:
        raise Stop(f"C2 is still {line.get('mpn')}")
    return f"C2 = {line['mpn']}"


def add_current():
    call(REG, "/api/idea/item", {"topic": "Max output current", "text": "300 mA (0.5 W in the regulator, about 46 °C above the room)"})
    call(REG, "/api/idea/draft/save", {})
    call(REG, "/api/idea/confirm", {})
    for net in ("+5V", "+3V3"):
        call(REG, "/api/net-currents", {"net": net, "amps": 0.3})
    return "300 mA on +5V and +3V3"


def datasheets():
    got = []
    for line in ("U1", "D1", "C2", "J1", "J2"):
        got.append(call(REG, "/api/parts/datasheet", {"line": line})["datasheet"])
    return ", ".join(got)


def show_page(project, doc):
    path = HOME / "projects" / project / "sources" / doc
    if hasattr(os, "startfile"):
        os.startfile(path)
    print(f"        opened {path}")


def confirm_pins():
    """U1 against its datasheet page; the others by a reason. Each only after the person looked and said yes."""
    data = call(REG, "/api/pins/confirm-data?line=U1")
    doc = next(d for d in data["docs"] if d["name"].startswith("AMS1117"))
    show_page(REG, doc["name"])
    print("        U1 in the design: " + ", ".join(f"pin {p['num']} = {p['name']} ({p['net']})" for p in data["pins"]))
    if not yes("        Page 1 of the datasheet, SOT-223: 1 = Ground/Adjust, 2 = VOUT, 3 = VIN, tab = VOUT. Does it match?"):
        raise Stop("U1 was not confirmed")
    call(REG, "/api/pins/confirm", {"line": "U1", "evidence": [{"doc": doc["name"], "sha256": doc["sha256"], "page": 1}]})
    asks = [
        ("D1", "LTST-C191GKT.pdf", "Page 1: the cathode is the end with the T-shaped mark. In the design pad 2 = C goes to GND and pad 1 = A to the resistor. Correct?",
         "Polarity checked by eye: cathode (pad 2) to GND, anode (pad 1) to the resistor."),
        ("C2", "CA45-A010K226T.pdf", "Page 9: the dark bar marks the positive end. In the design pad 1 is + and goes to +3V3, pad 2 goes to GND. Correct?",
         "Polarity checked by eye: the bar (positive end) is pad 1, on +3V3; pad 2 is on GND."),
        ("J1", "WJ500V-5.08-2P.pdf", "A plain 2-pin screw terminal with no polarity of its own; pin 1 = +5V, pin 2 = GND. Fine?",
         "A plain 2-pin connector with no polarity of its own; pin 1 is +5V and pin 2 is GND."),
        ("J2", "A2541WV-2P.pdf", "A plain 2-pin header with no polarity of its own; pin 1 = +3V3, pin 2 = GND. Fine?",
         "A plain 2-pin connector with no polarity of its own; pin 1 is +3V3 and pin 2 is GND."),
    ]
    for line, pdf, question, reason in asks:
        if line in ("D1", "C2"):
            show_page(REG, pdf)
        if not yes(f"        {line}: {question}"):
            raise Stop(f"{line} was not confirmed")
        call(REG, "/api/pins/accept", {"line": line, "reason": reason})
    return "U1, D1, C2, J1, J2"


# ------------------------------------------------------------------ the Altium project

def drop_empty_sheet(prj):
    """Take the empty Main.SchDoc out of the project file (Altium closed) and renumber the [DocumentN] sections."""
    text = prj.read_bytes().decode("utf-8-sig")
    parts = re.split(r"(?m)^(?=\[)", text)
    hit = [p for p in parts if re.match(r"\[Document\d+\]\r?\nDocumentPath=Main\.SchDoc\r?\n", p)]
    if not hit:
        return "no empty sheet"
    if len(hit) > 1:
        raise Stop(f"{prj.name} names Main.SchDoc twice; remove it by hand in Altium")
    out, n = [], 0
    for p in parts:
        if p is hit[0]:
            continue
        if re.match(r"\[Document\d+\]", p):
            n += 1
            p = re.sub(r"^\[Document\d+\]", f"[Document{n}]", p, count=1)
        out.append(p)
    prj.with_suffix(".PrjPcb.before").write_bytes(prj.read_bytes())
    prj.write_bytes(b"\xef\xbb\xbf" + "".join(out).encode("utf-8"))
    sheet = prj.parent / "Main.SchDoc"
    if sheet.exists():
        sheet.replace(sheet.with_suffix(".SchDoc.before"))
    return "Main.SchDoc removed"


def altium_closed():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq X2.EXE"], capture_output=True, text=True).stdout
    while "X2.EXE" in out.upper():
        input("        Altium is open. Save your work, close Altium, then press Enter ")
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq X2.EXE"], capture_output=True, text=True).stdout


def said(res):
    notes = [str(res.get("summary") or "")] + [f"NOTE {w}" for w in (res.get("warnings") or [])[:4]]
    if res.get("problems"):
        raise Stop("the step ended with problems: " + "; ".join(str(p) for p in res["problems"][:5]))
    if res.get("stopped"):
        raise Stop("the step was stopped")
    return " | ".join(n for n in notes if n)[:600]


def altium_steps(project):
    yield "library", lambda: said(call(project, "/api/library/build", {}))
    yield "draw", lambda: said(call(project, "/api/altium/draw-schematic", {"replace": True}))
    yield "erc", lambda: said(call(project, "/api/altium/erc", {}))
    yield "place", lambda: said(call(project, "/api/altium/place", {"replace": True, "ignore_hand": True}))
    yield "route", lambda: said(call(project, "/api/altium/route", {"replace": True, "ignore_hand": True}))
    yield "drc", lambda: said(call(project, "/api/altium/drc", {}))
    yield "outputs", lambda: said(call(project, "/api/altium/run-outjob", {}))
    yield "gerber zip", lambda: str(call(project, "/api/jlc/gerber-zip", {}).get("zip") or "")


def pack(project):
    prj = altium_files(project)
    for old in prj.parent.glob("*.before"):
        old.unlink()
    r = subprocess.run([sys.executable, "tools/pack_example.py", str(HOME / "projects" / project), str(prj.parent)],
                       cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise Stop(f"pack failed: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout.strip()


# ------------------------------------------------------------------ main

def main():
    if not (REPO / "pcb.py").is_file() or not (REPO / "examples" / REG).is_dir():
        sys.exit("Run this from the pcb-advisor-clean folder (the one with pcb.py in it).")
    if os.name != "nt" and not DRY:
        sys.exit("Altium runs on Windows only. Use --dry-run to try the other steps here.")
    env = {**os.environ, "PCB_ADVISOR_HOME": str(HOME), "PYTHONUTF8": "1"}
    HOME.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "pcb.py", "init"], cwd=REPO, env=env, check=True, stdout=subprocess.DEVNULL)
    # the datasheets are looked at by a person here: no engine is needed
    subprocess.run([sys.executable, "pcb.py", "config", "datasheet_reading.auto", "false"], cwd=REPO, env=env, check=True, stdout=subprocess.DEVNULL)
    with open(HOME / "server.log", "a", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "pcb.py", "serve", "--port", str(PORT), "--no-browser"], cwd=REPO, env=env, stdout=log, stderr=log)
    try:
        for _ in range(60):
            try:
                call(REG, "/api/state", timeout=20)
                break
            except (OSError, Stop):
                if server.poll() is not None:
                    raise Stop(f"the server did not start; see {HOME / 'server.log'}") from None
                time.sleep(1)
        print(f"\nWorkspace: {HOME}\nWatch it live: http://localhost:{PORT}\n")
        if "agreed" not in done():
            print("Changes to Regulator-3V3:\n  - C2 becomes a 22 uF tantalum capacitor (CA45-A010K226T, LCSC C122643)\n"
                  "  - a new requirement: 300 mA maximum output current\n  - five parts are checked by you against their datasheets\n"
                  "Both boards: the empty sheet goes, then the library, schematic, placement, routing, checks and outputs are made again.\n")
            if not yes("Go on?"):
                return
            DONE.write_text(json.dumps(["agreed"]), encoding="utf-8")
        print(REG)
        step(f"{REG} capacitor", change_cap)
        step(f"{REG} max current", add_current)
        step(f"{REG} datasheets", datasheets)
        step(f"{REG} pins", confirm_pins)
        if not DRY:
            altium_closed()
        for project in (REG, BLK):
            print(project)
            step(f"{project} empty sheet", lambda p=project: drop_empty_sheet(altium_files(p)))
            if DRY:
                print("  (dry run: the Altium steps are " + ", ".join(n for n, _ in altium_steps(project)) + ")")
                continue
            for name, fn in altium_steps(project):
                step(f"{project} {name}", fn)
        if DRY:
            return
        print(f"\nBoth boards are done. Look at them once: http://localhost:{PORT}")
        print("Optional, for a real JLC DFM report: in Regulator-3V3 open the DFM page, upload the zip it shows to jlcdfm.com (your JLC\n"
              "account), then press Upload report > Find my report. Do it now, before you answer the next question.")
        if yes("Do both boards look right (schematic, layout, 3D)? y packs them into examples/"):
            for project in (REG, BLK):
                step(f"{project} pack", lambda p=project: pack(p))
            print("\nPacked. Send it back with:\n  git checkout -b new-examples\n  git add examples\n"
                  "  git commit -m \"Rebuild the example boards\"\n  git push -u origin new-examples")
    except Stop as exc:
        print(f"\nSTOPPED: {exc}\nNothing after this step ran. Fix it (or send this text to Claude) and run the same command again.")
        sys.exit(1)
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
